from rest_framework import serializers
from .models import Payment, SalesInvoice, SalesInvoiceItem


class SalesInvoiceItemSerializer(serializers.ModelSerializer):

    product_name = serializers.CharField(
        source="product.product_name",
        read_only=True
    )
    sr_number = serializers.CharField(
        source="product.sr_number",
        read_only=True
    )
    tax_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True
    )
    total_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True
    )

    class Meta:
        model = SalesInvoiceItem
        fields = [
            "id",
            "dispatch_item",
            "sales_order_line",
            "product",
            "product_name",
            "sr_number",
            "hsn_code",
            "quantity",
            "rate",
            "amount",
            "gst_percentage",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "tax_amount",
            "total_amount",
            "is_approved_excess",
            "remarks",
        ]
        read_only_fields = fields


class SalesInvoiceSerializer(serializers.ModelSerializer):
    """
    Read-only representation of an invoice draft. Drafts are created only
    from dispatches (see invoicing.services); there is no generic write path.
    """

    items = SalesInvoiceItemSerializer(
        many=True,
        read_only=True
    )
    customer_name = serializers.CharField(
        source="customer.name",
        read_only=True
    )
    dispatch_number = serializers.CharField(
        source="dispatch.dispatch_number",
        read_only=True,
        default=None
    )
    sales_order_number = serializers.CharField(
        source="sales_order.order_number",
        read_only=True,
        default=None
    )
    created_by_email = serializers.CharField(
        source="created_by.email",
        read_only=True,
        default=None
    )
    posted_to_tally_by_email = serializers.CharField(
        source="posted_to_tally_by.email",
        read_only=True,
        default=None
    )
    amount_paid = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True
    )
    balance_due = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True
    )

    payment_marked_by_email = serializers.EmailField(source="payment_marked_by.email", read_only=True, default=None)
    days_overdue = serializers.SerializerMethodField()

    def get_days_overdue(self, obj):
        """Days past the due date while unpaid (0 when not overdue)."""
        from django.utils import timezone
        if obj.status == "PAID" or not obj.due_date or obj.draft_status != "POSTED_TO_TALLY":
            return 0
        return max(0, (timezone.localdate() - obj.due_date).days)

    class Meta:
        model = SalesInvoice
        fields = [
            "id",
            "invoice_number",
            "customer",
            "customer_name",
            "dispatch",
            "dispatch_number",
            "sales_order",
            "sales_order_number",
            "invoice_date",
            "due_date",
            "taxable_amount",
            "tax_amount",
            "total_amount",
            "amount_paid",
            "balance_due",
            "status",
            "draft_status",
            "tally_invoice_number",
            "tally_invoice_date",
            "posted_to_tally_at",
            "posted_to_tally_by",
            "posted_to_tally_by_email",
            "created_by",
            "created_by_email",
            "remarks",
            "items",
            "created_at",
            "credit_days",
            "paid_on",
            "payment_marked_at",
            "payment_marked_by_email",
            "payment_remarks",
            "days_overdue",
        ]
        read_only_fields = fields


class AdjustInvoiceItemSerializer(serializers.Serializer):

    dispatch_item = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=0)


class AdjustInvoiceQuantitiesSerializer(serializers.Serializer):

    items = AdjustInvoiceItemSerializer(many=True, allow_empty=False)


class MarkPostedToTallySerializer(serializers.Serializer):

    tally_invoice_number = serializers.CharField(max_length=50, allow_blank=False, trim_whitespace=True)
    tally_invoice_date = serializers.DateField()


class MarkInvoicePaymentSerializer(serializers.Serializer):
    paid = serializers.BooleanField()
    paid_on = serializers.DateField(required=False, allow_null=True)
    remarks = serializers.CharField(max_length=255, required=False, allow_blank=True, trim_whitespace=True)


class PaymentSerializer(serializers.ModelSerializer):

    class Meta:
        model = Payment
        fields = [
            "id",
            "customer",
            "sales_invoice",
            "amount_paid",
            "payment_date",
            "payment_mode",
            "remarks",
            "created_at",
        ]
        read_only_fields = ["created_at"]