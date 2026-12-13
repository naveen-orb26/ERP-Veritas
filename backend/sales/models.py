from django.db import models

from django.core.exceptions import (
    ValidationError
)

from django.utils import timezone

from datetime import timedelta

from customers.models import Customer

from product_master.models import Product

from users.models import User


class SalesOrder(models.Model):

    STATUS_CHOICES = [

        ("DRAFT", "Draft"),

        ("CONFIRMED", "Confirmed"),

        (
            "IN_PRODUCTION",
            "In Production"
        ),

        (
            "QC_PENDING",
            "QC Pending"
        ),

        (
            "READY_TO_DISPATCH",
            "Ready To Dispatch"
        ),

        (
            "PARTIALLY_DISPATCHED",
            "Partially Dispatched"
        ),

        ("DISPATCHED", "Dispatched"),

        ("CLOSED", "Closed"),

        ("ON_HOLD", "On Hold"),

        ("CANCELLED", "Cancelled"),
    ]

    order_number = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        null=True,
    )

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT
    )

    customer_po_id = models.IntegerField(
        null=True,
        blank=True,
        help_text=(
            "Reference to customer "
            "purchase order"
        )
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT
    )

    order_date = models.DateField()

    delivery_lead_days = (
        models.PositiveIntegerField(
            null=True,
            blank=True,
            help_text=(
                "Promised delivery "
                "lead time in days"
            )
        )
    )

    expected_delivery_date = (
        models.DateField(
            null=True,
            blank=True
        )
    )

    priority_flag = models.BooleanField(
        default=False
    )

    is_locked = models.BooleanField(
        default=False
    )

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default="DRAFT"
    )

    subtotal_amount = (
        models.DecimalField(
            max_digits=12,
            decimal_places=2,
            default=0
        )
    )

    tax_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    remarks = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:

        ordering = ["-id"]

    def __str__(self):

        return self.order_number

    # -----------------------------------
    # QUANTITY DERIVATIONS
    # -----------------------------------

    @property
    def total_order_quantity(self):

        return sum(
            line.effective_fulfilment_target
            for line in self.lines.all()
        )

    @property
    def total_fulfilled_quantity(self):

        return sum(
            line.fulfilled_quantity
            for line in self.lines.all()
        )

    @property
    def pending_quantity(self):

        return max(
            0,
            self.total_order_quantity
            -
            self.total_fulfilled_quantity
        )

    # -----------------------------------
    # DELIVERY ANALYTICS
    # -----------------------------------

    @property
    def remaining_days(self):

        if not self.expected_delivery_date:
            return None

        return (
            self.expected_delivery_date
            -
            timezone.now().date()
        ).days

    # -----------------------------------
    # STATUS LOGIC
    # -----------------------------------

    def update_status_based_on_fulfillment(
        self
    ):

        if self.status in [
            "ON_HOLD",
            "CANCELLED",
            "CLOSED",
        ]:
            return

        total = (
            self.total_order_quantity
        )

        fulfilled = (
            self.total_fulfilled_quantity
        )

        if total == 0:
            return

        if fulfilled == 0:
            self.status = "CONFIRMED"
        elif fulfilled < total or any(line.fulfilled_quantity < line.effective_fulfilment_target for line in self.lines.all()):
            self.status = "PARTIALLY_DISPATCHED"
        else:
            self.status = "DISPATCHED"

        self.save(
            update_fields=["status"]
        )

    # -----------------------------------
    # SAVE LOGIC
    # -----------------------------------

    def _next_order_number(self):
        """
        SO-{year of order date}-{sequence}. Continues from the highest number
        used that year, so deleting an order never makes a number repeat.
        """
        from django.utils import timezone as tz

        order_date = self.order_date if hasattr(self.order_date, "year") else tz.localdate()
        prefix = f"SO-{order_date.year}-"
        last = (
            SalesOrder.objects.filter(order_number__startswith=prefix)
            .values_list("order_number", flat=True)
        )
        numbers = [int(n[len(prefix):]) for n in last if n[len(prefix):].isdigit()]
        sequence = max(numbers, default=0) + 1
        while SalesOrder.objects.filter(order_number=f"{prefix}{sequence:05d}").exists():
            sequence += 1
        return f"{prefix}{sequence:05d}"

    def save(self, *args, **kwargs):

        # -----------------------------
        # ORDER NUMBER GENERATION
        # -----------------------------

        if not self.order_number:
            self.order_number = self._next_order_number()

        # -----------------------------
        # DELIVERY DATE CALCULATION
        # -----------------------------

        if (

            self.order_date and

            self.delivery_lead_days
            is not None and

            not self.expected_delivery_date
        ):

            self.expected_delivery_date = (

                self.order_date
                +
                timedelta(
                    days=self.delivery_lead_days
                )
            )

        # -----------------------------
        # LEAD DAYS CALCULATION
        # -----------------------------

        elif (

            self.order_date and

            self.expected_delivery_date and

            self.delivery_lead_days
            is None
        ):

            self.delivery_lead_days = (

                self.expected_delivery_date
                -
                self.order_date

            ).days

        super().save(
            *args,
            **kwargs
        )
            
class SalesOrderLine(models.Model):

    sales_order = models.ForeignKey(

        SalesOrder,

        related_name="lines",

        on_delete=models.CASCADE
    )

    product = models.ForeignKey(

        Product,

        on_delete=models.PROTECT
    )

    # -----------------------------------
    # PRODUCT SNAPSHOTS
    # -----------------------------------

    sr_number = models.CharField(
        max_length=100
    )

    gst_percentage = (
        models.DecimalField(
            max_digits=5,
            decimal_places=2,
            default=0
        )
    )

    quantity = models.PositiveIntegerField()

    agreed_fulfilment_quantity = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Agreed fulfilment target quantity; initialized to original quantity."
    )

    agreed_excess_unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Negotiated unit price for customer-approved surplus (defaults to contracted unit price)."
    )

    FULFILMENT_STATUS_CHOICES = [
        ("PENDING_PRODUCTION", "Pending Production"),
        ("PARTIALLY_PRODUCED", "Partially Produced"),
        ("PRODUCTION_COMPLETE", "Production Complete"),
        ("INSPECTION_COMPLETE", "Inspection Complete"),
        ("PACKING_COMPLETE", "Packing Complete"),
        ("PARTIALLY_DISPATCHED", "Partially Dispatched"),
        ("SHORTAGE_PENDING_APPROVAL", "Shortage Pending Approval"),
        ("APPROVED_PARTIAL", "Approved Partial Delivery"),
        ("SHORTAGE_WAIVED", "Shortage Waived"),
        ("SURPLUS_PENDING_DECISION", "Surplus Pending Decision"),
        ("APPROVED_EXCESS", "Approved Excess Delivery"),
        ("SURPLUS_RETAINED_AS_STOCK", "Surplus Retained as Stock"),
        ("FULFILLED", "Fulfilled"),
    ]

    fulfilment_status = models.CharField(
        max_length=40,
        choices=FULFILMENT_STATUS_CHOICES,
        default="PENDING_PRODUCTION"
    )

    customer_approval_ref = models.CharField(
        max_length=100,
        blank=True,
        help_text="Customer communication or PO amendment reference"
    )

    customer_approval_notes = models.TextField(
        blank=True,
        help_text="Details of customer agreed commercial quantity adjustments"
    )

    approved_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="approved_order_lines"
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True
    )

    approval_reason = models.CharField(
        max_length=255,
        blank=True
    )

    is_shortage_waived = models.BooleanField(
        default=False,
        help_text="True if remaining shortage balance was formally waived / written off by customer agreement."
    )

    waived_quantity = models.PositiveIntegerField(
        null=True,
        blank=True,
        default=None,
        help_text="Explicit quantity formally written off/waived by customer agreement."
    )

    shortage_waiver_date = models.DateTimeField(
        null=True,
        blank=True
    )

    shortage_waiver_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="waived_order_lines"
    )

    shortage_waiver_customer_ref = models.CharField(
        max_length=100,
        blank=True,
        help_text="Customer PO amendment or formal approval reference for the shortage waiver."
    )

    shortage_waiver_notes = models.TextField(
        blank=True
    )

    is_production_closed = models.BooleanField(
        default=False,
        help_text="True if production for this order line has been explicitly closed by user."
    )

    production_closed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="closed_production_order_lines"
    )

    production_closed_at = models.DateTimeField(
        null=True,
        blank=True
    )

    production_closed_reason = models.TextField(
        blank=True
    )

    closed_batches_summary = models.TextField(
        blank=True,
        help_text="Summary of batch numbers frozen at closure."
    )

    fulfilled_quantity = (
        models.PositiveIntegerField(
            default=0
        )
    )

    # -----------------------------------
    # PRICING
    # -----------------------------------

    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    line_total = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    # -----------------------------------
    # GST BREAKUP
    # -----------------------------------

    cgst_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    sgst_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    igst_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    remarks = models.TextField(
        blank=True
    )

    class Meta:

        ordering = ["id"]

   
    def __str__(self):

        return (

            f"{self.sales_order.order_number}"
            f" | "
            f"{self.sr_number}"
        )

    @property
    def has_valid_shortage_waiver(self):
        """
        Validates complete waiver-specific approval evidence:
        1. is_shortage_waived flag is explicitly True.
        2. Stored waived_quantity is explicitly defined (> 0).
        3. Dedicated shortage_waiver_by user is recorded.
        4. Dedicated shortage_waiver_date timestamp is recorded.
        5. Dedicated shortage_waiver_customer_ref is recorded.
        6. Dedicated shortage_waiver_notes are recorded.
        Generic approval fields (approved_by, customer_approval_ref, approval_reason from Option A/B)
        CANNOT activate or serve as fallbacks for a shortage waiver.
        Excess approval and shortage waiver remain completely separate commercial decisions.
        """
        if not self.is_shortage_waived:
            return False
        if not (self.waived_quantity and self.waived_quantity > 0):
            return False
        if not self.shortage_waiver_by_id:
            return False
        if not self.shortage_waiver_date:
            return False
        if not (self.shortage_waiver_customer_ref and self.shortage_waiver_customer_ref.strip()):
            return False
        if not (self.shortage_waiver_notes and self.shortage_waiver_notes.strip()):
            return False
        return True

    @property
    def effective_fulfilment_target(self):
        """
        Approved effective fulfilment target for this line.
        If complete waiver-specific approval evidence is present,
        the target is reduced by the explicitly stored waived_quantity:
            base_target - waived_quantity
        Original quantity is preserved immutable.
        Subsequent production does not alter this explicitly stored commercial target.
        """
        base_target = self.agreed_fulfilment_quantity or self.quantity
        if self.has_valid_shortage_waiver:
            return max(0, base_target - self.waived_quantity)
        return base_target

    @property
    def pending_quantity(self):
        target = self.effective_fulfilment_target
        return max(
            0,
            target
            -
            self.fulfilled_quantity
        )

    @property
    def dispatched_quantity(self):
        return sum(
            self.dispatch_items.filter(
                dispatch__status__in=["DISPATCHED", "DELIVERED"]
            ).values_list(
                "dispatched_quantity",
                flat=True
            )
        )

    @property
    def remaining_to_dispatch(self):
        target = self.effective_fulfilment_target
        return max(
            target
            -
            self.dispatched_quantity,
            0
        )
    
    @property
    def packed_quantity(self):
        from packing.models import Packet
        return sum(
            Packet.objects.filter(
                sales_order_line=self,
                allocation_type="ORDER"
            ).values_list(
                "units_in_packet",
                flat=True
            )
        )

    @property
    def allocated_stock_quantity(self):
        """Total units in finished stock allocated/reserved for this line but not yet physically packed."""
        from packing.models import Packet
        return sum(
            Packet.objects.filter(
                sales_order_line=self,
                allocation_type="STOCK",
                reservation_status="RESERVED"
            ).values_list("units_in_packet", flat=True)
        )

    @property
    def cumulative_packed_quantity(self):
        """Cumulative packed units across all historical packets for this line."""
        return self.packed_quantity

    @property
    def available_packed_quantity(self):
        """Units currently packed, available, first quality, and undispatched for this line."""
        from packing.models import Packet
        return sum(
            Packet.objects.filter(
                sales_order_line=self,
                status="AVAILABLE",
                allocation_type="ORDER",
                quality_grade="FIRST_QUALITY",
                dispatch_entries__isnull=True
            ).values_list("units_in_packet", flat=True)
        )

    @property
    def remaining_to_pack(self):
        """Remaining agreed units that still need to be packed."""
        target = self.effective_fulfilment_target
        return max(target - self.packed_quantity, 0)

    @property
    def cumulative_accepted_quantity(self):
        """Sum of accepted quantities across all inspection records under this line's job cards (excluding rework)."""
        from packing.models import Inspection
        return sum(
            Inspection.objects.filter(
                batch__production__production_request__sales_order_line=self
            ).exclude(
                batch__production__is_rework=True
            ).values_list("accepted_quantity", flat=True)
        )

    @property
    def cumulative_rejected_quantity(self):
        """Sum of rejected quantities across all inspection records under this line's job cards (excluding rework)."""
        from packing.models import Inspection
        vals = Inspection.objects.filter(
            batch__production__production_request__sales_order_line=self
        ).exclude(
            batch__production__is_rework=True
        ).values_list("rejected_quantity", flat=True)
        return sum(v for v in vals if v is not None)

    @property
    def active_planned_production_quantity(self):
        """
        Total in-flight planned quantity across:
        1. Active batches (not yet completed/inspected/cancelled, NOT frozen, and excluding rework)
        2. Active Job Cards that have not yet been batched (unbatched planned quantity in active Job Cards, excluding rework)
        """
        from production.models import Production, ProductionBatch
        active_batch_qty = sum(
            ProductionBatch.objects.filter(
                production__production_request__sales_order_line=self
            ).exclude(
                production__is_rework=True
            ).exclude(
                status__in=["INSPECTION_COMPLETE", "PACKING_COMPLETE", "COMPLETED", "CANCELLED"]
            ).exclude(
                is_frozen=True
            ).values_list("planned_quantity", flat=True)
        )
        active_job_cards = Production.objects.filter(
            production_request__sales_order_line=self,
            status__in=["DRAFT", "READY", "IN_PROGRESS"]
        ).exclude(
            is_rework=True
        )
        if self.is_production_closed:
            active_job_cards = active_job_cards.filter(is_shortage_recovery=True)

        unbatched_jc_qty = sum(
            max(0, jc.planned_quantity - jc.allocated_to_batches)
            for jc in active_job_cards
        )
        return active_batch_qty + unbatched_jc_qty

    @property
    def has_pending_production(self):
        """Returns True if there is still active planned production for this order line."""
        return self.active_planned_production_quantity > 0

    @property
    def commercial_surplus_quantity(self):
        """
        Total cumulative surplus produced beyond the original order quantity.
        Only evaluated when no active production batches remain pending.
        """
        if self.has_pending_production:
            return 0
        return max(0, self.cumulative_accepted_quantity - self.quantity)

    @property
    def unresolved_surplus_quantity(self):
        """
        Surplus quantity that is currently awaiting a commercial decision.
        Evaluates cumulative accepted production against the agreed fulfilment target
        and any surplus quantity already retained as finished stock.
        Only evaluated when no active production batches remain pending.
        """
        if self.has_pending_production:
            return 0
        target_qty = self.agreed_fulfilment_quantity or self.quantity
        stock_retained = self.stock_surplus_packed_quantity
        return max(0, self.cumulative_accepted_quantity - target_qty - stock_retained)

    @property
    def surplus_pending_decision(self):
        """Returns True if there is unresolved commercial surplus awaiting customer decision."""
        return self.unresolved_surplus_quantity > 0

    @property
    def order_packed_quantity(self):
        """Total units packed into ORDER-allocated packets for this line."""
        from packing.models import Packet
        return sum(
            Packet.objects.filter(
                sales_order_line=self,
                allocation_type="ORDER"
            ).values_list("units_in_packet", flat=True)
        )

    @property
    def stock_surplus_packed_quantity(self):
        """Total units packed into STOCK packets originating from this line."""
        from packing.models import Packet
        return sum(
            Packet.objects.filter(
                originating_sales_order_line=self,
                allocation_type="STOCK"
            ).values_list("units_in_packet", flat=True)
        )

    @property
    def commercial_shortage_quantity(self):
        """
        Commercial shortage is calculated cumulatively at the SalesOrderLine level.
        Only evaluated when no active production batches remain pending and shortage is not formally waived.
        """
        if self.has_pending_production or self.has_valid_shortage_waiver:
            return 0
        target = self.effective_fulfilment_target
        return max(0, target - self.cumulative_accepted_quantity)

    @property
    def outstanding_unproduced_quantity(self):
        """
        Genuine outstanding quantity needing additional production (shortage recovery).
        Accounts for:
        - effective target quantity (0 if shortage was formally waived)
        - cumulative accepted quantity
        - active in-flight planned batch quantities
        """
        if self.has_valid_shortage_waiver:
            return 0
        total_accounted = self.cumulative_accepted_quantity + self.active_planned_production_quantity
        target = self.effective_fulfilment_target
        return max(0, target - total_accounted)

    def clean(self):
        super().clean()
        target_qty = self.effective_fulfilment_target
        if self.fulfilled_quantity > target_qty:
            raise ValidationError(
                f"Fulfilled quantity ({self.fulfilled_quantity}) cannot exceed agreed target ({target_qty})."
            )

    def save(self, *args, **kwargs):
        if self.agreed_fulfilment_quantity is None and self.quantity is not None:
            self.agreed_fulfilment_quantity = self.quantity
        super().save(*args, **kwargs)


class SalesOrderEditLog(models.Model):

    sales_order = models.ForeignKey(

        SalesOrder,

        on_delete=models.CASCADE,

        related_name="edit_logs"
    )

    field_name = models.CharField(
        max_length=100
    )

    old_value = models.TextField(
        null=True,
        blank=True
    )

    new_value = models.TextField(
        null=True,
        blank=True
    )

    changed_by = models.ForeignKey(

        User,

        on_delete=models.PROTECT
    )

    changed_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:

        ordering = ["-changed_at"]

    def __str__(self):

        return (

            f"{self.sales_order.order_number}"
            f" | "
            f"{self.field_name}"
        )