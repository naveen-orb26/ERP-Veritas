from rest_framework import serializers
from .models import Payment, SalesInvoice, SalesInvoiceItem


class SalesInvoiceItemSerializer(serializers.ModelSerializer):

    class Meta:
        model = SalesInvoiceItem
        fields = [
            "id",
            "product",
            "quantity",
            "rate",
            "amount",
            "remarks",
        ]
class SalesInvoiceSerializer(serializers.ModelSerializer):

    items = SalesInvoiceItemSerializer(
        many=True,
        read_only=True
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

    class Meta:
        model = SalesInvoice
        fields = [
            "id",
            "invoice_number",
            "customer",
            "dispatch",
            "sales_order",
            "invoice_date",
            "due_date",
            "total_amount",
            "amount_paid",
            "balance_due",
            "status",
            "remarks",
            "items",
            "created_at",
        ]
class SalesInvoiceCreateUpdateSerializer(serializers.ModelSerializer):

    items = SalesInvoiceItemSerializer(many=True)

    class Meta:
        model = SalesInvoice
        fields = [
            "invoice_number",
            "customer",
            "dispatch",
            "sales_order",
            "invoice_date",
            "due_date",
            "total_amount",
            "status",
            "remarks",
            "items",
        ]

    def create(self, validated_data):
        from django.db import transaction
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError as DRFValidationError
        items_data = validated_data.pop("items")

        with transaction.atomic():
            invoice = SalesInvoice(**validated_data)
            try:
                invoice.full_clean()
            except DjangoValidationError as e:
                raise DRFValidationError(e.message_dict if hasattr(e, 'message_dict') else e.messages)
            invoice.save()

            for item in items_data:
                inv_item = SalesInvoiceItem(
                    invoice=invoice,
                    **item
                )
                try:
                    inv_item.full_clean()
                except DjangoValidationError as e:
                    raise DRFValidationError(e.message_dict if hasattr(e, 'message_dict') else e.messages)
                inv_item.save()

            return invoice

    def update(self, instance, validated_data):
        from django.db import transaction
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError as DRFValidationError
        items_data = validated_data.pop(
            "items",
            None
        )

        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)

            try:
                instance.full_clean()
            except DjangoValidationError as e:
                raise DRFValidationError(e.message_dict if hasattr(e, 'message_dict') else e.messages)
            instance.save()

            if items_data is not None:
                instance.items.all().delete()

                for item in items_data:
                    inv_item = SalesInvoiceItem(
                        invoice=instance,
                        **item
                    )
                    try:
                        inv_item.full_clean()
                    except DjangoValidationError as e:
                        raise DRFValidationError(e.message_dict if hasattr(e, 'message_dict') else e.messages)
                    inv_item.save()

            return instance    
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