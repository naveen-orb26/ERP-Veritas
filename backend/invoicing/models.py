from django.conf import settings
from django.db import models
from django.utils import timezone

from customers.models import Customer
from product_master.models import Product



from django.core.exceptions import ValidationError

class SalesInvoice(models.Model):

    # Legacy payment status (P1-B1). Payments are tracked in Tally for now,
    # so this stays UNPAID in practice and is not shown in the UI.
    STATUS_CHOICES = [
        ("UNPAID", "Unpaid"),
        ("PARTIAL", "Partial"),
        ("PAID", "Paid"),
    ]

    # Tally workflow: the ERP produces drafts; a person keys them into Tally
    # and records the Tally invoice reference here.
    DRAFT_STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("POSTED_TO_TALLY", "Posted to Tally"),
    ]

    invoice_number = models.CharField(
        max_length=50,
        unique=True
    )

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT
    )

    dispatch = models.ForeignKey(
        "dispatch.Dispatch",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices",
        help_text="Originating dispatch record once goods have physically left the factory"
    )

    sales_order = models.ForeignKey(
        "sales.SalesOrder",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices"
    )

    invoice_date = models.DateField(
        default=timezone.now
    )

    due_date = models.DateField(
        null=True,
        blank=True
    )

    taxable_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Sum of item amounts before GST"
    )

    tax_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="Sum of item CGST + SGST + IGST"
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text="taxable_amount + tax_amount"
    )

    draft_status = models.CharField(
        max_length=20,
        choices=DRAFT_STATUS_CHOICES,
        default="DRAFT"
    )

    tally_invoice_number = models.CharField(
        max_length=50,
        blank=True,
        help_text="Invoice number issued by Tally for this draft"
    )

    tally_invoice_date = models.DateField(
        null=True,
        blank=True,
        help_text="Invoice date as entered in Tally"
    )

    posted_to_tally_at = models.DateTimeField(
        null=True,
        blank=True
    )

    posted_to_tally_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices_posted_to_tally"
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices_created"
    )

    pdf_path = models.CharField(
        max_length=255,
        blank=True
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="UNPAID"
    )

    # Customer credit days at the time of posting to Tally; due_date =
    # tally_invoice_date + credit_days. Kept so later master changes do not
    # move the due date of invoices already issued.
    credit_days = models.PositiveIntegerField(null=True, blank=True)
    # Semi-automatic payment tracking: a manager marks the invoice paid/unpaid.
    paid_on = models.DateField(null=True, blank=True)
    payment_marked_at = models.DateTimeField(null=True, blank=True)
    payment_marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices_payment_marked",
    )
    payment_remarks = models.CharField(max_length=255, blank=True)
    remarks = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def amount_paid(self):
        """
        Aggregate of all payments recorded against this invoice.
        Always returns a Decimal, never None.
        """
        from decimal import Decimal
        total = sum((p.amount_paid for p in self.payments.all()), Decimal("0.00"))
        return Decimal(str(total)) if total else Decimal("0.00")

    @property
    def balance_due(self):
        """
        Remaining uncollected balance for this invoice: max(0, total_amount - amount_paid).
        Always returns a Decimal.
        """
        from decimal import Decimal
        balance = Decimal(str(self.total_amount or "0.00")) - self.amount_paid
        return max(Decimal("0.00"), balance)

    def clean(self):
        super().clean()
        if self.dispatch and not self.dispatch.is_eligible_for_invoice:
            raise ValidationError(
                f"Dispatch {self.dispatch.dispatch_number} is in status '{self.dispatch.status}'. "
                f"Invoicing is only permitted once a dispatch reaches DISPATCHED (or DELIVERED)."
            )

    def update_payment_status(self):
        from decimal import Decimal
        total_paid = self.amount_paid
        total_amount = Decimal(str(self.total_amount or "0.00"))

        if total_paid == Decimal("0.00"):
            self.status = "UNPAID"
        elif total_paid < total_amount:
            self.status = "PARTIAL"
        else:
            self.status = "PAID"

        super().save(update_fields=["status"])

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.invoice_number


class SalesInvoiceItem(models.Model):

    invoice = models.ForeignKey(
        SalesInvoice,
        related_name="items",
        on_delete=models.CASCADE
    )

    dispatch_item = models.ForeignKey(
        "dispatch.DispatchItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoice_items",
        help_text="Originating dispatch item; ensures invoiced quantity cannot exceed actual dispatched quantity"
    )

    sales_order_line = models.ForeignKey(
        "sales.SalesOrderLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoice_items"
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT
    )

    quantity = models.PositiveIntegerField(
        help_text="Invoiced quantity; strictly bounded by actual dispatched quantity"
    )

    rate = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Taxable amount: quantity x rate"
    )

    hsn_code = models.CharField(
        max_length=20,
        blank=True,
        help_text="HSN code snapshot from the product"
    )

    gst_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        help_text="GST rate snapshot from the sales order line"
    )

    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    igst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    is_approved_excess = models.BooleanField(
        default=False,
        help_text="Bills units beyond the original order quantity at the agreed excess rate"
    )

    remarks = models.TextField(blank=True)

    @property
    def tax_amount(self):
        return (self.cgst_amount or 0) + (self.sgst_amount or 0) + (self.igst_amount or 0)

    @property
    def total_amount(self):
        return (self.amount or 0) + self.tax_amount

    def clean(self):
        super().clean()
        if self.dispatch_item:
            # Determine existing billed quantity if updating
            existing_billed = 0
            if self.pk:
                orig = SalesInvoiceItem.objects.filter(pk=self.pk).first()
                if orig:
                    existing_billed = orig.quantity

            available_to_invoice = self.dispatch_item.uninvoiced_quantity + existing_billed
            if self.quantity > available_to_invoice:
                raise ValidationError(
                    f"Cannot invoice {self.quantity} units. Only {available_to_invoice} uninvoiced units remain "
                    f"for dispatch item {self.dispatch_item.id} (Dispatched: {self.dispatch_item.dispatched_quantity})."
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Invoice-{self.invoice_id} Item-{self.id}"
    
class Payment(models.Model):

    PAYMENT_MODE_CHOICES = [
        ("CASH", "Cash"),
        ("BANK", "Bank Transfer"),
        ("UPI", "UPI"),
        ("CHEQUE", "Cheque"),
    ]

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT
    )

    sales_invoice = models.ForeignKey(
        SalesInvoice,
        related_name="payments",
        on_delete=models.PROTECT
    )

    amount_paid = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    payment_date = models.DateField(
        default=timezone.now
    )

    payment_mode = models.CharField(
        max_length=20,
        choices=PAYMENT_MODE_CHOICES
    )

    remarks = models.TextField(blank=True)

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return f"Payment-{self.id} | {self.sales_invoice.invoice_number}"