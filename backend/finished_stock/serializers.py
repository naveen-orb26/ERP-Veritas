from rest_framework import serializers

from .models import (
    FinishedStockPacket,
    FinishedStockMovement
)

from packing.models import Packet


class FinishedStockPacketSerializer(
    serializers.ModelSerializer
):

    packet_number = serializers.CharField(
        source="packet.packet_number",
        read_only=True
    )

    product_name = serializers.CharField(
        source="packet.product.product_name",
        read_only=True
    )

    customer_name = serializers.SerializerMethodField()

    quantity = serializers.IntegerField(
        source="packet.units_in_packet",
        read_only=True
    )

    quality_grade = serializers.CharField(
        source="packet.quality_grade",
        read_only=True
    )

    allocation_type = serializers.CharField(
        source="packet.allocation_type",
        read_only=True
    )

    class Meta:

        model = FinishedStockPacket

        fields = [
            "id",

            "packet",

            "packet_number",

            "product_name",

            "customer_name",

            "quantity",

            "quality_grade",

            "allocation_type",

            "added_to_stock_date",

            "status",
        ]

        read_only_fields = fields

    def get_customer_name(
        self,
        obj
    ):

        customer = obj.packet.customer

        return (
            str(customer)
            if customer
            else None
        )
    
class FinishedStockMovementSerializer(
    serializers.ModelSerializer
):

    class Meta:

        model = FinishedStockMovement

        fields = "__all__"

class StockAllocationRequestSerializer(serializers.Serializer):
    sales_order_line_id = serializers.IntegerField(
        min_value=1,
        required=True,
        error_messages={
            'required': 'sales_order_line_id is required.',
            'invalid': 'sales_order_line_id must be a valid integer.',
            'min_value': 'sales_order_line_id must be greater than zero.',
        }
    )
    quantity = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
        error_messages={
            'invalid': 'quantity must be a valid integer.',
            'min_value': 'quantity must be greater than zero.',
        }
    )
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        default='',
        error_messages={
            'invalid': 'reason must be a valid string.',
        }
    )

from .models import StockReworkOperation


class StockReworkOperationSerializer(serializers.ModelSerializer):
    rework_number = serializers.CharField(read_only=True)
    source_packet_number = serializers.CharField(source="source_packet.packet_number", read_only=True)
    source_product_name = serializers.CharField(source="source_packet.product.product_name", read_only=True)
    target_product_name = serializers.CharField(source="target_product.product_name", read_only=True)
    job_card_number = serializers.CharField(source="rework_job_card.job_card_number", read_only=True)
    destination_order_number = serializers.CharField(source="destination_sales_order_line.sales_order.order_number", read_only=True)

    class Meta:
        model = StockReworkOperation
        fields = [
            "id",
            "rework_number",
            "source_packet",
            "source_packet_number",
            "source_product_name",
            "input_quantity",
            "target_product",
            "target_product_name",
            "destination_sales_order_line",
            "destination_order_number",
            "rework_job_card",
            "job_card_number",
            "loss_quantity",
            "output_quantity",
            "reinspection",
            "status",
            "reason",
            "remarks",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "rework_number",
            "rework_job_card",
            "loss_quantity",
            "output_quantity",
            "reinspection",
            "status",
            "created_at",
            "updated_at",
        ]


class CreateStockReworkRequestSerializer(serializers.Serializer):
    source_packet_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="Primary key of the source Packet to send for rework"
    )
    packet_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="Alias for source_packet_id"
    )
    input_quantity = serializers.IntegerField(
        min_value=1,
        required=True,
        error_messages={
            "required": "input_quantity is required.",
            "min_value": "input_quantity must be greater than zero.",
            "invalid": "input_quantity must be a valid integer.",
        }
    )
    target_product_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1
    )
    destination_sales_order_line_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1
    )
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        default=""
    )
    remarks = serializers.CharField(
        required=False,
        allow_blank=True,
        default=""
    )

    def validate(self, attrs):
        source_id = attrs.get("source_packet_id") or attrs.get("packet_id")
        if not source_id:
            raise serializers.ValidationError({"source_packet_id": "Either source_packet_id or packet_id is required."})
        attrs["source_packet_id"] = source_id
        return attrs


class RecordProcessLossRequestSerializer(serializers.Serializer):
    loss_quantity = serializers.IntegerField(
        min_value=0,
        required=True,
        error_messages={
            "required": "loss_quantity is required.",
            "min_value": "loss_quantity cannot be negative.",
            "invalid": "loss_quantity must be a valid integer.",
        }
    )
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        default=""
    )
    weight_kg = serializers.DecimalField(
        required=False,
        allow_null=True,
        max_digits=10,
        decimal_places=3,
        min_value=0
    )


class CompleteReworkQCRequestSerializer(serializers.Serializer):
    accepted_quantity = serializers.IntegerField(
        min_value=0,
        required=True,
        error_messages={
            "required": "accepted_quantity is required.",
            "min_value": "accepted_quantity cannot be negative.",
            "invalid": "accepted_quantity must be a valid integer.",
        }
    )
    rejected_quantity = serializers.IntegerField(
        min_value=0,
        required=True,
        error_messages={
            "required": "rejected_quantity is required.",
            "min_value": "rejected_quantity cannot be negative.",
            "invalid": "rejected_quantity must be a valid integer.",
        }
    )
    remarks = serializers.CharField(
        required=False,
        allow_blank=True,
        default=""
    )
    units_per_packet = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1
    )


class CancelReworkRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        default=""
    )
