from django.db import models
from django.utils import timezone
from datetime import date

from django.core.exceptions import ValidationError

from product_master.models import Product
from sales.models import SalesOrderLine
from users.models import User

from production.models import (
    Production,
    ProductionBatch,
)

class Inspection(models.Model):

    batch = models.ForeignKey(

        ProductionBatch,

        on_delete=models.CASCADE,

        related_name="inspections",

    )
    STATUS_CHOICES = [

        ("PENDING", "Pending"),

        ("COMPLETED", "Completed"),

    ]

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="PENDING",
    )

    accepted_quantity = models.PositiveIntegerField()

    rejected_quantity = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    REJECTED_RESOLUTION_CHOICES = [
        ("NONE", "None"),
        ("PENDING_DECISION", "Pending Decision"),
        ("PARTIALLY_RESOLVED", "Partially Resolved"),
        ("RESOLVED", "Resolved"),
        ("MOVED_TO_STOCK", "Moved to Stock"),
        ("SCRAPPED", "Scrapped"),
    ]

    rejected_resolution = models.CharField(
        max_length=30,
        choices=REJECTED_RESOLUTION_CHOICES,
        default="NONE"
    )

    rejected_resolution_date = models.DateTimeField(
        null=True,
        blank=True
    )

    rejected_resolution_notes = models.TextField(
        blank=True
    )

    inspection_date = models.DateField(
        default=date.today
    )

    SURPLUS_DECISION_CHOICES = [
        ("NONE", "None"),
        ("PENDING_DECISION", "Pending Decision"),
        ("INCLUDE_IN_ORDER", "Include in Order"),
        ("RETAIN_AS_STOCK", "Retain as Stock"),
    ]

    surplus_decision = models.CharField(
        max_length=30,
        choices=SURPLUS_DECISION_CHOICES,
        default="NONE"
    )

    surplus_quantity = models.PositiveIntegerField(
        default=0,
        help_text="Surplus units beyond batch plan"
    )

    SHORTAGE_DECISION_CHOICES = [
        ("NONE", "None"),
        ("PENDING_DECISION", "Pending Decision"),
        ("APPROVED_PARTIAL", "Approved Partial Delivery"),
        ("SHORTAGE_JOB_CARD", "Shortage Job Card Scheduled"),
    ]

    shortage_decision = models.CharField(
        max_length=30,
        choices=SHORTAGE_DECISION_CHOICES,
        default="NONE"
    )

    shortage_quantity = models.PositiveIntegerField(
        default=0,
        help_text="Shortage units below batch plan"
    )

    is_reinspection = models.BooleanField(
        default=False,
        help_text="True if this inspection is for reworked stock"
    )

    remarks = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    inspected_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True
        )


    @property
    def product(self):

        return (
            self.batch
            .production
            .product
        )
    
    @property
    def job_card(self):

        return (
            self.batch
            .production
        )
    

    @property
    def production_request(self):

        return (
            self.batch
            .production
            .production_request
        )

    @property
    def total_inspected(self):

        return (

            self.accepted_quantity
            +
            (self.rejected_quantity or 0)
        )

    @property
    def sales_order_line(self):

        return (
            self.batch
            .production
            .production_request
            .sales_order_line
        )


    @property
    def sales_order(self):

        line = self.sales_order_line

        return (
            line.sales_order
            if line else None
        )


    @property
    def customer(self):

        order = self.sales_order

        return (
            order.customer
            if order else None
        )

    @property
    def accepted_packed_quantity(self):
        """Sum of units in packets packed from accepted production (excluding rejected recoveries)."""
        return sum(
            self.packets.filter(is_rejected_recovery=False).values_list(
                "units_in_packet",
                flat=True
            )
        )

    @property
    def packed_quantity(self):
        """Cumulative packed units for this inspection across all packets."""
        return sum(
            self.packets.values_list(
                "units_in_packet",
                flat=True
            )
        )

    @property
    def remaining_to_pack(self):
        """Remaining accepted quantity eligible for packing (not reduced by rejected recoveries)."""
        return max(
            self.accepted_quantity - self.accepted_packed_quantity,
            0
        )

    @property
    def resolved_rejected_quantity(self):
        """Total rejected units that have been resolved via scrap or move-to-stock."""
        return sum(
            self.rejection_resolutions.values_list("quantity", flat=True)
        )

    @property
    def remaining_rejected_quantity(self):
        """Remaining rejected quantity pending resolution."""
        rejected = self.rejected_quantity or 0
        return max(rejected - self.resolved_rejected_quantity, 0)

    @property
    def shortage_quantity(self):
        """Discrepancy between batch planned quantity and accepted quantity."""
        return max(
            self.batch.planned_quantity - self.accepted_quantity,
            0
        )

    def clean(self):
        super().clean()
        is_persisted = False
        orig_batch_id = None
        if self.pk:
            orig = Inspection.objects.filter(pk=self.pk).values("batch_id").first()
            if orig:
                is_persisted = True
                orig_batch_id = orig["batch_id"]

        if not is_persisted:
            # Reject creating a new Inspection if target batch is frozen
            if self.batch_id and getattr(self.batch, "is_frozen", False):
                raise ValidationError(f"Cannot record inspection for frozen batch {self.batch.batch_number}.")
        else:
            # Existing Inspection: reject reassigning to a different frozen batch
            if self.batch_id != orig_batch_id:
                if self.batch_id and getattr(self.batch, "is_frozen", False):
                    raise ValidationError(
                        f"Cannot reassign inspection to frozen batch {self.batch.batch_number}."
                    )

        # Rework inspection validation
        if self.batch_id and getattr(getattr(self.batch, "production", None), "is_rework", False):
            self.is_reinspection = True
            if self.batch.actual_quantity is None:
                raise ValidationError(
                    "Process-loss accounting must be completed before inspection is permitted for rework batch (actual_quantity is not set)."
                )
            if self.batch.actual_quantity < 0 or self.batch.actual_quantity > self.batch.planned_quantity:
                raise ValidationError(
                    f"Invalid actual quantity ({self.batch.actual_quantity}). Must be between 0 and planned quantity ({self.batch.planned_quantity})."
                )
            total = (self.accepted_quantity or 0) + (self.rejected_quantity or 0)
            if total != self.batch.actual_quantity:
                raise ValidationError(
                    f"Sum of accepted ({self.accepted_quantity}) and rejected ({self.rejected_quantity}) "
                    f"must equal batch actual quantity submitted for QC ({self.batch.actual_quantity})."
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        if (self.rejected_quantity or 0) > 0 and self.rejected_resolution == "NONE":
            self.rejected_resolution = "PENDING_DECISION"
        elif (self.rejected_quantity or 0) == 0:
            self.rejected_resolution = "NONE"
        super().save(*args, **kwargs)

    def __str__(self):
        return ( f"Inspection-{self.id} | "f"{self.batch.batch_number}" )

    
class Packet(models.Model):

    STATUS_CHOICES = [
        ("AVAILABLE", "Available"),
        ("IN_STOCK", "In Stock"),
        ("DISPATCHED", "Dispatched"),
    ]

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="AVAILABLE"
    )

    QUALITY_GRADE_CHOICES = [
        ("FIRST_QUALITY", "First Quality"),
        ("SECONDS", "Seconds / Substandard"),
    ]

    quality_grade = models.CharField(
        max_length=20,
        choices=QUALITY_GRADE_CHOICES,
        default="FIRST_QUALITY"
    )

    is_rejected_recovery = models.BooleanField(
        default=False,
        help_text="True if this packet was produced from reclassified rejected stock."
    )

    ALLOCATION_CHOICES = [
        ("ORDER", "Order"),
        ("PROJECTION", "Projection"),
        ("STOCK", "Stock"),
    ]

    inspection = models.ForeignKey(
        Inspection,
        on_delete=models.CASCADE,
        related_name="packets"
    )

    packet_number = models.CharField(
        max_length=50,
        unique=True,
        blank=True
    )
    packet_sequence = models.PositiveIntegerField(
        editable=False
    )
        
    units_in_packet = models.PositiveIntegerField()

    is_partial_packet = models.BooleanField(
        default=False,
        editable=False,
    )
        
    manufacture_date = models.DateField(
        default=timezone.now
    )

    allocation_type = models.CharField(
        max_length=20,
        choices=ALLOCATION_CHOICES
    )

    sales_order_line = models.ForeignKey(
        SalesOrderLine,
        null=True,
        blank=True,
        on_delete=models.SET_NULL
    )

    parent_packet = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reallocated_packets"
    )

    RESERVATION_STATUS_CHOICES = [
        ("UNRESERVED", "Unreserved"),
        ("RESERVED", "Reserved"),
        ("UNDER_REWORK", "Under Rework"),
    ]

    reservation_status = models.CharField(
        max_length=20,
        choices=RESERVATION_STATUS_CHOICES,
        default="UNRESERVED",
        help_text="UNRESERVED: available for any compatible order. RESERVED: allocated to a destination order. UNDER_REWORK: locked for rework."
    )

    is_split_packet = models.BooleanField(
        default=False,
        help_text="True if this packet was produced from splitting a parent packet"
    )

    # Immutable original source provenance
    originating_sales_order_line = models.ForeignKey(
        SalesOrderLine,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="originating_packets",
        help_text="Original Sales Order Line for which this material was produced"
    )

    originating_job_card = models.ForeignKey(
        Production,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="originating_packets",
        help_text="Original Job Card under which this material was produced"
    )

    originating_batch = models.ForeignKey(
        ProductionBatch,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="originating_packets",
        help_text="Original Batch under which this material was produced"
    )

    remarks = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    @property
    def product(self):

        return (
            self.inspection
            .batch
            .production
            .product
        )

    @property
    def production(self):

        return (
            self.inspection
            .batch
            .production
        )

    @property
    def production_request(self):

        return self.production.production_request

    @property
    def sales_order(self):

        return (
            self.sales_order_line.sales_order
            if self.sales_order_line
            else None
        )

    @property
    def customer(self):

        order = self.sales_order

        return (
            order.customer
            if order
            else None
        )


    @property
    def label_data(self):

        return {

            "packet_number": self.packet_number,

            "packet_sequence": self.packet_sequence,

            "is_partial_packet": self.is_partial_packet,

            "customer_name": (
                str(self.customer)
                if self.customer
                else None
            ),

            "sales_order_number": (     
                self.sales_order.order_number
                if self.sales_order
                else None
            ),

            "product_name": (
                self.product.product_name
            ),

            "base_unit": (
                self.product.base_unit
            ),

            "quantity": self.units_in_packet,

            "job_card_number": (
                self.production.job_card_number
            ),

            "batch_number": (
                self.inspection.batch.batch_number
            ),

            "manufacture_date": (
                self.manufacture_date
            ),
        }

    def _ensure_packet_number(self):
        if not self.packet_number:
            request = self.production_request
            if self.allocation_type != "STOCK" and request and not self.sales_order_line:
                if request.source_type == "SALES_ORDER":
                    self.allocation_type = "ORDER"
                    self.sales_order_line = request.sales_order_line
                elif request.source_type == "PROJECTION":
                    self.allocation_type = "PROJECTION"
                    self.sales_order_line = request.sales_order_line
                else:
                    self.allocation_type = "STOCK"
                    self.sales_order_line = None
            elif self.allocation_type == "STOCK" and self.reservation_status != "RESERVED":
                self.sales_order_line = None

            product = self.product
            sample = getattr(product, "development_sample", None)
            mid_code = sample.mid_code if sample else "GEN"

            if self.allocation_type == "ORDER":
                reference = (
                    self.sales_order_line.sales_order.order_number
                    if self.sales_order_line and self.sales_order_line.sales_order
                    else "ORD"
                )
            elif self.allocation_type == "PROJECTION":
                reference = f"PRJ{request.id}" if request else "PRJ"
            else:
                batch_ref = (
                    self.inspection.batch.batch_number
                    if hasattr(self, "inspection") and self.inspection and self.inspection.batch
                    else "STK"
                )
                reference = f"STK-{batch_ref}"

            prefix = f"PKT-{mid_code}-{reference}-"
            sequence = (
                Packet.objects.filter(inspection=self.inspection).count() + 1
            )
            candidate = f"{prefix}{sequence:03d}"
            while Packet.objects.filter(packet_number=candidate).exists():
                sequence += 1
                candidate = f"{prefix}{sequence:03d}"

            self.packet_sequence = sequence
            self.packet_number = candidate

    def clean(self):
        super().clean()
        if self.units_in_packet is not None and self.units_in_packet <= 0:
            raise ValidationError("Packet units must be greater than zero.")

        if hasattr(self, "inspection") and self.inspection_id:
            self._ensure_packet_number()

            existing_packed = Packet.objects.filter(
                inspection=self.inspection
            )
            if self.pk:
                existing_packed = existing_packed.exclude(pk=self.pk)

            # For regular production packets (not rejected stock recovery),
            # total packed cannot exceed accepted quantity
            if self.allocation_type != "STOCK" and not self.is_rejected_recovery:
                total_accepted_packed = existing_packed.filter(
                    is_rejected_recovery=False
                ).aggregate(
                    total=models.Sum("units_in_packet")
                )["total"] or 0

                if total_accepted_packed + (self.units_in_packet or 0) > self.inspection.accepted_quantity:
                    max_allowed = max(self.inspection.accepted_quantity - total_accepted_packed, 0)
                    raise ValidationError(
                        f"Cannot pack {self.units_in_packet} units. Only {max_allowed} units remain eligible for packing in this inspection."
                    )

            # If allocated to an order line, total ORDER units cannot exceed agreed fulfilment target
            if self.allocation_type == "ORDER" and self.sales_order_line:
                target_qty = self.sales_order_line.agreed_fulfilment_quantity or self.sales_order_line.quantity
                existing_order_packed = Packet.objects.filter(
                    sales_order_line=self.sales_order_line,
                    allocation_type="ORDER"
                )
                if self.pk:
                    existing_order_packed = existing_order_packed.exclude(pk=self.pk)
                total_order_units = existing_order_packed.aggregate(
                    s=models.Sum("units_in_packet")
                )["s"] or 0

                if total_order_units + (self.units_in_packet or 0) > target_qty:
                    max_allocable = max(0, target_qty - total_order_units)
                    raise ValidationError(
                        f"Cannot pack {self.units_in_packet} units as ORDER for {self.sales_order_line}. "
                        f"Agreed fulfilment target is {target_qty}, with {total_order_units} units already packed. "
                        f"Only {max_allocable} units remain eligible for ORDER packing. "
                        f"Any excess production requires customer commercial approval (Option A) to increase the agreed target, "
                        f"or must be retained as finished stock (Option B)."
                    )

    def save(self, *args, **kwargs):
        self._ensure_packet_number()
        self.full_clean()
        super().save(*args, **kwargs)

        # Synchronize 1:1 FinishedStockPacket record via service
        from packing.services import sync_packet_to_finished_stock
        sync_packet_to_finished_stock(self)

        # Check if inspection and batch are now fully packed
        if self.inspection and self.inspection.remaining_to_pack == 0:
            batch = self.inspection.batch
            if batch.packing_completed and batch.status != "PACKING_COMPLETE":
                batch.status = "PACKING_COMPLETE"
                batch.save(update_fields=["status"])
                from production.workflow import update_job_card_status, update_production_request_status
                update_job_card_status(batch.production)
                if batch.production.production_request:
                    update_production_request_status(batch.production.production_request)

    def __str__(self):

        return self.packet_number


class ScrapLog(models.Model):

    scrap_number = models.CharField(
        max_length=50,
        blank=True
    )

    scrap_date = models.DateField(
        default=timezone.localdate
    )

    inspection = models.ForeignKey(
        Inspection,
        on_delete=models.SET_NULL,
        related_name="scrap_logs",
        null=True,
        blank=True,
        help_text="Inspection record; set to NULL if inspection is deleted to preserve scrap history"
    )

    batch = models.ForeignKey(
        ProductionBatch,
        on_delete=models.SET_NULL,
        related_name="scrap_logs",
        null=True,
        blank=True,
        help_text="Batch record; set to NULL if batch is deleted to preserve scrap history"
    )

    production_request = models.ForeignKey(
        "production.ProductionRequest",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scrap_logs"
    )

    job_card = models.ForeignKey(
        "production.Production",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scrap_logs"
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="scrap_logs"
    )

    # Immutable text snapshots for audit resilience
    product_code_snapshot = models.CharField(
        max_length=100,
        blank=True
    )

    job_card_number_snapshot = models.CharField(
        max_length=50,
        blank=True
    )

    batch_number_snapshot = models.CharField(
        max_length=50,
        blank=True
    )

    quantity = models.PositiveIntegerField(
        help_text="Scrapped quantity in base units"
    )

    unit_of_measurement = models.CharField(
        max_length=50,
        blank=True,
        help_text="Product base unit of measurement"
    )

    weight_kg = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        null=True,
        blank=True,
        help_text="Optional physical scale measurement in kg"
    )

    reason = models.CharField(
        max_length=255,
        blank=True
    )

    remarks = models.TextField(
        blank=True
    )

    logged_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        super().clean()
        if self.quantity is not None and self.quantity <= 0:
            raise ValidationError({"quantity": "Scrap quantity must be greater than zero."})
        if self.weight_kg is not None and self.weight_kg < 0:
            raise ValidationError({"weight_kg": "Weight cannot be negative."})

    def save(self, *args, **kwargs):
        if self.inspection and not self.batch:
            self.batch = self.inspection.batch
        if self.batch and not self.product:
            self.product = self.batch.production.product
        if self.product and not self.product_code_snapshot:
            self.product_code_snapshot = self.product.sr_number
        if self.product and not self.unit_of_measurement:
            self.unit_of_measurement = self.product.base_unit
        if self.batch and not self.batch_number_snapshot:
            self.batch_number_snapshot = self.batch.batch_number
        if self.batch and self.batch.production:
            if not self.job_card:
                self.job_card = self.batch.production
            if not self.job_card_number_snapshot:
                self.job_card_number_snapshot = self.batch.production.job_card_number
            if not self.production_request and self.batch.production.production_request:
                self.production_request = self.batch.production.production_request
        if not self.scrap_date:
            self.scrap_date = timezone.localdate()
        self.clean()
        super().save(*args, **kwargs)
        if not self.scrap_number:
            self.scrap_number = f"SCRAP-{self.id:05d}"
            ScrapLog.objects.filter(pk=self.pk).update(scrap_number=self.scrap_number)

    def __str__(self):
        code = self.product_code_snapshot or (self.product.sr_number if self.product else "N/A")
        return f"{self.scrap_number or f'SCRAP-{self.id}'} | {code} | {self.quantity}"


class InspectionRejectionResolution(models.Model):
    """
    Append-only audit record of partial or full resolution of rejected inspection material.
    Under Phase 3B rules, all newly created resolutions must be SCRAP.
    Historical MOVE_TO_STOCK records remain preserved and queryable.
    """
    ACTION_CHOICES = [
        ("SCRAP", "Scrap"),
        ("MOVE_TO_STOCK", "Move to Stock"),
    ]

    inspection = models.ForeignKey(
        Inspection,
        on_delete=models.CASCADE,
        related_name="rejection_resolutions"
    )

    action = models.CharField(
        max_length=20,
        choices=ACTION_CHOICES
    )

    quantity = models.PositiveIntegerField(
        help_text="Quantity resolved in base units"
    )

    packet = models.ForeignKey(
        "packing.Packet",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rejection_resolutions"
    )

    scrap_log = models.ForeignKey(
        "packing.ScrapLog",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rejection_resolutions"
    )

    reason = models.CharField(
        max_length=255,
        blank=True
    )

    remarks = models.TextField(
        blank=True
    )

    resolved_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="positive_rejection_resolution_quantity"
            )
        ]

    def clean(self):
        super().clean()
        # Enforce Phase 3B rule: new records must only be SCRAP
        if self.pk is None and self.action == "MOVE_TO_STOCK":
            raise ValidationError(
                {"action": "Under Phase 3B rules, new rejection resolutions must be SCRAP. Moving rejections to stock (MOVE_TO_STOCK) is no longer permitted."}
            )
        if self.quantity is not None and self.quantity <= 0:
            raise ValidationError({"quantity": "Resolution quantity must be greater than zero."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"RESOLVE-{self.id} | Inspection-{self.inspection_id} | {self.action} | {self.quantity}"

