from django.db import models
from django.utils import timezone

from packing.models import Packet
from product_master.models import Product


from users.models import User

class FinishedStockPacket(models.Model):

    STATUS_CHOICES = [
        ("IN_STOCK", "In Stock"),
        ("RESERVED", "Reserved"),
        ("UNDER_REWORK", "Under Rework"),
        ("CONSUMED", "Consumed"),
    ]

    packet = models.OneToOneField(
        Packet,
        on_delete=models.CASCADE,
        related_name="stock_entry"
    )

    added_to_stock_date = models.DateField(
        default=timezone.now
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="IN_STOCK",
        help_text="IN_STOCK: available on shelf. RESERVED: allocated to an order but still on shelf. UNDER_REWORK: undergoing rework. CONSUMED: physically dispatched."
    )

    def __str__(self):

        return self.packet.packet_number

    @property
    def product(self):

        return self.packet.product

    @property
    def units_in_packet(self):

        return self.packet.units_in_packet

    @property
    def customer(self):

        return self.packet.customer


class FinishedStockMovement(models.Model):

    MOVEMENT_CHOICES = [
        ("SURPLUS_IN", "Surplus In"),
        ("STOCK_OUT", "Stock Out"),
        ("RETURN_IN", "Return In"),
        ("RETURN_OUT", "Return Out"),
        ("ALLOCATED_TO_ORDER", "Allocated to Order"),
        ("RELEASED_FROM_ALLOCATION", "Released from Allocation"),
        ("SENT_TO_REWORK", "Sent to Rework"),
        ("REWORK_CANCELLED", "Rework Cancelled"),
        ("REWORK_CONSUMED", "Rework Consumed"),
        ("DISPATCHED", "Dispatched"),
    ]

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT
    )

    packet = models.ForeignKey(
        Packet,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stock_movements",
        help_text="Associated packet for itemized traceability"
    )

    created_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stock_movements"
    )

    movement_type = models.CharField(
        max_length=30,
        choices=MOVEMENT_CHOICES
    )

    quantity = models.PositiveIntegerField()

    date = models.DateField(
        default=timezone.now
    )

    reference_id = models.IntegerField(
        null=True,
        blank=True
    )

    remarks = models.TextField(
        blank=True
    )

    def __str__(self):

        return (
            f"{self.product} | "
            f"{self.movement_type}"
        )


class StockReworkOperation(models.Model):
    STATUS_CHOICES = [
        ("INITIATED", "Initiated"),
        ("IN_PROGRESS", "In Progress"),
        ("REINSPECTION_PENDING", "Reinspection Pending"),
        ("COMPLETED", "Completed"),
        ("CANCELLED", "Cancelled"),
    ]

    rework_number = models.CharField(
        max_length=50,
        unique=True,
        blank=True
    )

    source_packet = models.ForeignKey(
        Packet,
        on_delete=models.PROTECT,
        related_name="rework_operations",
        help_text="Stock packet (or split child packet) allocated to rework"
    )

    input_quantity = models.PositiveIntegerField(
        help_text="Quantity sent for rework in product base unit"
    )

    target_product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="rework_operations"
    )

    destination_sales_order_line = models.ForeignKey(
        'sales.SalesOrderLine',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rework_operations",
        help_text="Optional SalesOrderLine this rework is fulfilling"
    )

    rework_job_card = models.OneToOneField(
        "production.Production",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rework_operation"
    )

    loss_quantity = models.PositiveIntegerField(
        default=0,
        help_text="Scrapped / lost quantity during rework; logged to ScrapLog"
    )

    output_quantity = models.PositiveIntegerField(
        default=0,
        help_text="Good output quantity submitted to reinspection"
    )

    reinspection = models.OneToOneField(
        "packing.Inspection",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rework_source"
    )

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default="INITIATED"
    )

    reason = models.CharField(
        max_length=255,
        blank=True
    )

    remarks = models.TextField(
        blank=True
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.rework_number:
            today_str = timezone.now().strftime("%Y%m%d")
            prefix = f"RWK-{today_str}-"
            from django.db.models import Max
            last_number = StockReworkOperation.objects.filter(
                rework_number__startswith=prefix
            ).aggregate(Max("rework_number"))["rework_number__max"]

            if last_number:
                try:
                    last_seq = int(last_number.split("-")[-1])
                    seq = last_seq + 1
                except (ValueError, IndexError):
                    seq = 1
            else:
                seq = 1

            self.rework_number = f"{prefix}{seq:04d}"

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.rework_number or f'RWK-{self.id}'} | Input: {self.input_quantity}"
