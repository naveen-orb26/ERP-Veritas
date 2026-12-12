from django.db import models, transaction
from django.utils import timezone
from django.core.exceptions import ValidationError
from sales.models import (
    SalesOrder,
    SalesOrderLine,
)

class Dispatch(models.Model):

    dispatch_number = models.CharField(
        max_length=30,
        unique=True,
        blank=True,
        null = True,
    )

    sales_order = models.ForeignKey(
        SalesOrder,
        on_delete=models.PROTECT,
        related_name="dispatches"
    )

    awb_number = models.CharField(
        max_length=100,
        blank=True,
        null=True,
    )

    transporter = models.CharField(
        max_length=100,
        blank=True
    )

    dispatch_date = models.DateField(
        default=timezone.now
    )

    
    remarks = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )   

    delivery_partner = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    vehicle_number = models.CharField(
        max_length=50,
        blank=True,
        null=True
    )   

    STATUS_CHOICES = [
        ("PREPARED", "Prepared"),
        ("DISPATCHED", "Dispatched"),
        ("DELIVERED", "Delivered"),
    ]

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="DISPATCHED",
        help_text="DISPATCHED triggers invoice eligibility. DELIVERED is independent receipt confirmation."
    )

    delivered_date = models.DateField(
        null=True,
        blank=True,
        help_text="Confirmed customer delivery receipt date"
    )

    delivery_proof_ref = models.CharField(
        max_length=100,
        blank=True,
        help_text="POD tracking or signed delivery confirmation reference"
    )

    delivery_notes = models.TextField(
        blank=True
    )

    @property
    def is_eligible_for_invoice(self):
        """Invoicing is permitted once goods reach DISPATCHED or DELIVERED. PREPARED is not eligible."""
        return self.status in ["DISPATCHED", "DELIVERED"]


    @property
    def quantity_dispatched(self):

        return sum(
            self.packets.values_list(
                "packet__units_in_packet",
                flat=True
            )
        )

    @property
    def total_quantity(self):

        return sum(

            self.items.values_list(

                "dispatched_quantity",

                flat=True
            )
        )

    @property
    def total_quantity(self):

        return sum(

            self.items.values_list(

                "dispatched_quantity",

                flat=True
            )
        )

    VALID_TRANSITIONS = {
        "PREPARED": ["PREPARED", "DISPATCHED"],
        "DISPATCHED": ["DISPATCHED", "DELIVERED"],
        "DELIVERED": ["DELIVERED"],
    }

    def clean(self):
        super().clean()
        if self.pk:
            orig = Dispatch.objects.filter(pk=self.pk).values("status").first()
            if orig:
                current_status = orig["status"]
                allowed = self.VALID_TRANSITIONS.get(current_status, [current_status])
                if self.status not in allowed:
                    raise ValidationError(
                        f"Cannot transition dispatch from {current_status} to {self.status}."
                    )
        if self.status == "DELIVERED" and not self.delivered_date:
            self.delivered_date = timezone.localdate()

    def delete(self, *args, **kwargs):
        if self.status in ["DISPATCHED", "DELIVERED"]:
            raise ValidationError(
                "Cannot delete a dispatch that has already been DISPATCHED or DELIVERED."
            )
        super().delete(*args, **kwargs)

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        old_status = None
        if not is_new:
            old_status = Dispatch.objects.filter(pk=self.pk).values_list("status", flat=True).first()

        if not self.dispatch_number:

            today = timezone.localdate()

            prefix = (
                f"DSP-"
                f"{today.strftime('%Y%m%d')}"
            )

            last = (

                Dispatch.objects

                .filter(
                    dispatch_number__startswith=prefix
                )

                .order_by(
                    "-dispatch_number"
                )

                .first()
            )

            if last:

                sequence = int(

                    last.dispatch_number
                    .split("-")[-1]

                ) + 1

            else:

                sequence = 1

            self.dispatch_number = (

                f"{prefix}-"

                f"{sequence:03d}"
            )

        self.full_clean()
        super().save(*args, **kwargs)

        # Atomic transition trigger: PREPARED -> DISPATCHED
        if old_status == "PREPARED" and self.status == "DISPATCHED":
            self._execute_dispatch_transition()

    @transaction.atomic
    def _execute_dispatch_transition(self):
        """
        Executes atomic transition from PREPARED to DISPATCHED:
        1. Transitions all allocated Packets to DISPATCHED and FinishedStockPackets to CONSUMED.
        2. Recalculates line.fulfilled_quantity = line.dispatched_quantity for all affected order lines.
        3. Re-evaluates fulfilment reconciliation for each affected line.
        4. Updates order-level fulfilment status.
        """
        from packing.models import Packet
        from finished_stock.models import FinishedStockPacket
        from sales.services import evaluate_sales_order_line_reconciliation

        # 1. Update allocated packets
        packet_ids = list(
            DispatchPacket.objects.filter(
                dispatch_item__dispatch=self
            ).values_list("packet_id", flat=True)
        )
        if packet_ids:
            Packet.objects.filter(id__in=packet_ids).update(status="DISPATCHED")
            FinishedStockPacket.objects.filter(packet_id__in=packet_ids).update(status="CONSUMED")

        # 2. Recalculate affected SalesOrderLines
        affected_line_ids = set(
            self.items.values_list("sales_order_line_id", flat=True)
        )
        for line_id in affected_line_ids:
            line = SalesOrderLine.objects.get(pk=line_id)
            line.fulfilled_quantity = line.dispatched_quantity
            line.save(update_fields=["fulfilled_quantity"])
            evaluate_sales_order_line_reconciliation(line)

        # 3. Update order-level status
        self.sales_order.update_status_based_on_fulfillment()

    def __str__(self):

        return (

            f"{self.dispatch_number}"

            f" | "

            f"{self.sales_order.order_number}"
        )


class DispatchItem(models.Model):

    dispatch = models.ForeignKey(

        Dispatch,

        on_delete=models.CASCADE,

        related_name="items"
    )

    sales_order_line = models.ForeignKey(

        SalesOrderLine,

        on_delete=models.PROTECT,

        related_name="dispatch_items"
    )

    dispatched_quantity = models.PositiveIntegerField()

    remarks = models.TextField(
        blank=True
    )

    @property
    def packed_quantity(self):

        from packing.models import Packet

        return sum(

            Packet.objects.filter(

                sales_order_line=
                self.sales_order_line,

                status="AVAILABLE"

            ).values_list(

                "units_in_packet",

                flat=True
            )
        )

    @property
    def allocated_quantity(self):

        return sum(

            self.packets.values_list(

                "packet__units_in_packet",

                flat=True
            )
        )

    @property
    def invoiced_quantity(self):
        """Sum of quantities billed against this dispatch item."""
        return sum(self.invoice_items.values_list("quantity", flat=True))

    @property
    def uninvoiced_quantity(self):
        """Dispatched quantity remaining to be invoiced."""
        return max(0, self.dispatched_quantity - self.invoiced_quantity)


    def clean(self):
        super().clean()

        if self.dispatched_quantity <= 0:
            raise ValidationError(
                "Dispatch quantity must be greater than zero."
            )

        # Protection against modification under DISPATCHED or DELIVERED
        if self.pk:
            orig = DispatchItem.objects.filter(pk=self.pk).values("dispatched_quantity", "dispatch__status", "sales_order_line_id").first()
            if orig:
                if orig["dispatch__status"] in ["DISPATCHED", "DELIVERED"]:
                    if self.dispatched_quantity != orig["dispatched_quantity"] or self.sales_order_line_id != orig["sales_order_line_id"]:
                        raise ValidationError(
                            "Cannot modify items of a dispatch that has already been DISPATCHED or DELIVERED."
                        )
                    return

        # Remaining quantity check:
        prepared_other_qty = sum(
            self.sales_order_line.dispatch_items
            .filter(dispatch__status="PREPARED")
            .exclude(pk=self.pk)
            .values_list("dispatched_quantity", flat=True)
        )
        remaining_allowed = self.sales_order_line.remaining_to_dispatch - prepared_other_qty
        if self.dispatched_quantity > remaining_allowed:
            raise ValidationError(
                f"Only {remaining_allowed} quantity remains available for dispatch."
            )

    def delete(self, *args, **kwargs):
        if self.dispatch.status in ["DISPATCHED", "DELIVERED"]:
            raise ValidationError(
                "Cannot delete items from a dispatch that has already been DISPATCHED or DELIVERED."
            )
        line = self.sales_order_line
        super().delete(*args, **kwargs)
        # In PREPARED state, deleting DispatchItem cascades to DispatchPacket.
        # Packets are still AVAILABLE so they cleanly return to available stock.
        # Ensure line fulfilled quantity and order status remain consistent:
        line.fulfilled_quantity = line.dispatched_quantity
        line.save(update_fields=["fulfilled_quantity"])
        from sales.services import evaluate_sales_order_line_reconciliation
        evaluate_sales_order_line_reconciliation(line)
        line.sales_order.update_status_based_on_fulfillment()
        
    @transaction.atomic
    def save(self, *args, **kwargs):

        creating = self.pk is None

        self.full_clean()

        super().save(*args, **kwargs)

        from packing.models import Packet
        from finished_stock.models import FinishedStockPacket

        if not creating:
            existing_allocated = sum(self.packets.values_list("packet__units_in_packet", flat=True))
            if existing_allocated == self.dispatched_quantity:
                return
            # On PREPARED item, quantity changed: reallocate packets
            self.packets.all().delete()

        # Lock eligible available packets for this sales order line
        available_packets = list(
            Packet.objects.select_for_update()
            .filter(
                sales_order_line=self.sales_order_line,
                status="AVAILABLE",
                allocation_type="ORDER",
                quality_grade="FIRST_QUALITY",
                dispatch_entries__isnull=True
            )
            .order_by("manufacture_date", "packet_number")
        )

        total_available = sum(p.units_in_packet for p in available_packets)
        if self.dispatched_quantity > total_available:
            raise ValidationError(
                f"Not enough eligible packed quantity available. Requested: {self.dispatched_quantity}, Available first-quality units: {total_available}."
            )

        remaining = self.dispatched_quantity
        allocated_packets = []

        for packet in available_packets:
            if remaining <= 0:
                break

            if packet.units_in_packet <= remaining:
                allocated_packets.append(packet)
                remaining -= packet.units_in_packet
            else:
                raise ValidationError(
                    f"Packet {packet.packet_number} contains {packet.units_in_packet} units, but only {remaining} units are needed. "
                    f"Discrete packaging requires exact packet allocation."
                )

        if remaining > 0:
            raise ValidationError(
                "Not enough packed quantity is available for dispatch."
            )

        for packet in allocated_packets:
            DispatchPacket.objects.create(
                dispatch_item=self,
                packet=packet
            )

        # If parent dispatch is ALREADY DISPATCHED or DELIVERED, execute transition immediately
        if self.dispatch.status in ["DISPATCHED", "DELIVERED"]:
            packet_ids = [p.id for p in allocated_packets]
            Packet.objects.filter(id__in=packet_ids).update(status="DISPATCHED")
            FinishedStockPacket.objects.filter(packet_id__in=packet_ids).update(status="CONSUMED")

            self.sales_order_line.fulfilled_quantity = self.sales_order_line.dispatched_quantity
            self.sales_order_line.save(update_fields=["fulfilled_quantity"])
            self.sales_order_line.sales_order.update_status_based_on_fulfillment()
            from sales.services import evaluate_sales_order_line_reconciliation
            evaluate_sales_order_line_reconciliation(self.sales_order_line)
        
    def __str__(self):

        return (

            f"{self.dispatch.id} - "

            f"{self.sales_order_line}"
        )
    


class DispatchPacket(models.Model):

    dispatch_item = models.ForeignKey(

        DispatchItem,

        on_delete=models.CASCADE,

        related_name="packets"
    )

    packet = models.ForeignKey(
        "packing.Packet",
        on_delete=models.PROTECT,
        related_name="dispatch_entries"
    )

    class Meta:

        unique_together = [
            ("dispatch_item", "packet")
        ]

    def clean(self):
        super().clean()
        if self.dispatch_item.dispatch.status in ["DISPATCHED", "DELIVERED"] and self.packet.status == "DISPATCHED":
            raise ValidationError(
                "Packet has already been dispatched."
            )

        if self.packet.quality_grade != "FIRST_QUALITY":
            raise ValidationError(
                f"Cannot dispatch {self.packet.get_quality_grade_display()} packet for sales order. Only FIRST_QUALITY packets are eligible."
            )

        if self.packet.allocation_type != "ORDER":
            raise ValidationError(
                "Only ORDER-allocated packets can be dispatched for sales orders."
            )

        if self.packet.sales_order_line_id != self.dispatch_item.sales_order_line_id:
            raise ValidationError(
                f"Packet belongs to order line {self.packet.sales_order_line_id}, but dispatch item is for {self.dispatch_item.sales_order_line_id}."
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

        if self.dispatch_item.dispatch.status in ["DISPATCHED", "DELIVERED"]:
            from packing.services import dispatch_packet_service
            dispatch_packet_service(self.packet, self.dispatch_item)

    def __str__(self):

        return (

            f"{self.dispatch_item.dispatch.id}"

            f" | "

            f"{self.packet.packet_number}"
        )


from django.db.models.signals import pre_delete
from django.dispatch import receiver


@receiver(pre_delete, sender=Dispatch)
def prevent_dispatched_dispatch_deletion(sender, instance, **kwargs):
    if instance.status in ["DISPATCHED", "DELIVERED"]:
        raise ValidationError(
            "Cannot delete a dispatch that has already been DISPATCHED or DELIVERED."
        )


@receiver(pre_delete, sender=DispatchItem)
def prevent_dispatched_item_deletion(sender, instance, **kwargs):
    if instance.dispatch and instance.dispatch.status in ["DISPATCHED", "DELIVERED"]:
        raise ValidationError(
            "Cannot delete items from a dispatch that has already been DISPATCHED or DELIVERED."
        )