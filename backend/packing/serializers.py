from rest_framework import serializers
from .services import ( complete_inspection_workflow,)
from .models import (
    Inspection,
    InspectionRejectionResolution,
    Packet,
    ScrapLog,
)


class InspectionCreateSerializer(
    serializers.ModelSerializer
):

    total_inspected = serializers.IntegerField(
        read_only=True
    )

    product_name = serializers.CharField(
        source="batch.production.product.product_name",
        read_only=True,
    )

    batch_quantity = serializers.IntegerField(
        source="batch.planned_quantity",
        read_only=True,
    )

    job_card_number = serializers.CharField(
        source="batch.production.job_card_number",
        read_only=True,
    )

    batch_number = serializers.CharField(
        source="batch.batch_number",
        read_only=True,
    )

    customer_name = serializers.SerializerMethodField()

    inspector_name = serializers.SerializerMethodField()

    source_type = serializers.SerializerMethodField()

    reference_number = serializers.SerializerMethodField()

    order_number = serializers.SerializerMethodField()

    packed_quantity = serializers.SerializerMethodField()

    remaining_to_pack = serializers.SerializerMethodField()

    class Meta:

        model = Inspection

        fields = "__all__"

        read_only_fields = [

            "status",

            "inspected_by",

            "created_at",

            "updated_at",

        ]

    # ==========================================
    # DISPLAY FIELDS
    # ==========================================

    def get_order_number(self, obj):

        line = (
            obj.batch
            .production
            .production_request
            .sales_order_line
        )

        if line:

            return line.sales_order.order_number

        return None

    def get_reference_number(self, obj):

        request = (
            obj.batch
            .production
            .production_request
        )

        if request.source_type == "SALES_ORDER":

            line = request.sales_order_line

            if line:

                return line.sales_order.order_number

        if request.source_type == "PROJECTION":

            return f"PRJ-{request.id}"

        return f"MAN-{request.id}"

    def get_source_type(self, obj):

        return (
            obj.batch
            .production
            .production_request
            .source_type
        )

    def get_customer_name(self, obj):

        request = (
            obj.batch
            .production
            .production_request
        )

        line = getattr(
            request,
            "sales_order_line",
            None,
        )

        if line:

            return str(
                line.sales_order.customer
            )

        return None

    def get_inspector_name(self, obj):

        if not obj.inspected_by:

            return None

        return getattr(

            obj.inspected_by,

            "email",

            str(obj.inspected_by),

        )

    def get_packed_quantity(self, obj):

        return obj.packed_quantity

    def get_remaining_to_pack(self, obj):

        return obj.remaining_to_pack

    # ==========================================
    # VALIDATION
    # ==========================================

    def validate(self, data):

        batch = data["batch"]

        instance = getattr(
            self,
            "instance",
            None,
        )

        if (
            instance is None
            and
            Inspection.objects.filter(
                batch=batch
            ).exists()
        ):

            raise serializers.ValidationError(

                "Inspection already exists for this batch."

            )

        if batch.status != "PRODUCTION_COMPLETE":

            raise serializers.ValidationError(

                "Batch must be production complete before inspection."

            )

        accepted = data.get(
            "accepted_quantity",
            0,
        )

        rejected = (
            data.get(
                "rejected_quantity",
                0,
            )
            or 0
        )

        if accepted < 0:
            raise serializers.ValidationError("Accepted quantity cannot be negative.")

        if rejected < 0:
            raise serializers.ValidationError("Rejected quantity cannot be negative.")

        total = accepted + rejected

        is_rework = getattr(getattr(batch, "production", None), "is_rework", False)

        if is_rework:
            if batch.actual_quantity is None:
                raise serializers.ValidationError(
                    "Process-loss accounting must be completed before inspection is permitted for rework batch (actual_quantity is not set)."
                )
            if batch.actual_quantity < 0 or batch.actual_quantity > batch.planned_quantity:
                raise serializers.ValidationError(
                    f"Invalid actual quantity ({batch.actual_quantity}). Must be between 0 and planned quantity ({batch.planned_quantity})."
                )
            if total != batch.actual_quantity:
                raise serializers.ValidationError(
                    f"Accepted ({accepted}) + Rejected ({rejected}) "
                    f"must equal Batch Actual Quantity ({batch.actual_quantity})."
                )

        return data

    # ==========================================
    # CREATE
    # ==========================================

    def create(
        self,
        validated_data,
    ):

        request = self.context.get("request")

        if request and hasattr(request, "user") and request.user.is_authenticated:
            validated_data["inspected_by"] = request.user
        else:
            validated_data["inspected_by"] = None

        validated_data["status"] = "COMPLETED"

        inspection = super().create(
            validated_data
        )

        complete_inspection_workflow(
            inspection
        )

        return inspection
    
from rest_framework import serializers

from .models import Inspection


class InspectionListSerializer(serializers.ModelSerializer):

    batch_id = serializers.IntegerField(
        source="batch.id",
        read_only=True,
    )

    batch_number = serializers.CharField(
        source="batch.batch_number",
        read_only=True,
    )

    job_card_number = serializers.CharField(
        source="batch.production.job_card_number",
        read_only=True,
    )

    order_number = serializers.CharField(
        source="batch.production.production_request.sales_order_line.sales_order.order_number",
        read_only=True,
    )

    customer_name = serializers.CharField(
        source="batch.production.production_request.sales_order_line.sales_order.customer.company_name",
        read_only=True,
    )

    status = serializers.CharField(
        source="batch.status",
        read_only=True,
    )

    yet_to_inspect = serializers.SerializerMethodField()

    class Meta:

        model = Inspection

        fields = [
            "id",
            "batch_id",
            "batch_number",
            "job_card_number",
            "order_number",
            "customer_name",
            "accepted_quantity",
            "rejected_quantity",
            "rejected_resolution",
            "yet_to_inspect",
            "status",
        ]

    def get_yet_to_inspect(self, obj):

        return (
            obj.batch.planned_quantity
            - obj.accepted_quantity
            - obj.rejected_quantity
        )
    

class InspectionDetailSerializer(
    serializers.Serializer
):

    header = serializers.SerializerMethodField()

    product = serializers.SerializerMethodField()

    inspection_summary = serializers.SerializerMethodField()

    packet_summary = serializers.SerializerMethodField()

    workflow = serializers.SerializerMethodField()

    footer = serializers.SerializerMethodField()

    # ==========================================
    # HEADER
    # ==========================================

    def get_header(self, obj):

        production = obj.batch.production

        request = production.production_request

        line = request.sales_order_line

        order = (
            line.sales_order
            if line
            else None
        )

        return {

            "inspection_id": obj.id,

            "status": obj.status,

            "status_display": obj.get_status_display(),

            "inspection_date": obj.inspection_date,

            "batch_id": obj.batch.id,

            "batch_number": obj.batch.batch_number,

            "job_card_id": production.id,

            "job_card_number": production.job_card_number,

            "production_request_id": request.id,

            "production_request_number": (
                f"PR-{request.id}"
            ),

            "sales_order_id": (
                order.id
                if order
                else None
            ),

            "sales_order_number": (
                order.order_number
                if order
                else None
            ),

            "customer_name": (
                str(order.customer)
                if order
                else None
            ),

            "remarks": obj.remarks,

        }

    # ==========================================
    # PRODUCT
    # ==========================================

    def get_product(self, obj):

        product = obj.product

        request = self.context.get("request")

        return {

            "id": product.id,

            "sr_number": product.sr_number,

            "product_name": product.product_name,

            "category": product.category,

            "colour": product.color,

            "variant": product.size_or_variant,

            "base_unit": product.base_unit,

            "units_per_base_unit": (
                product.units_per_base_unit
            ),

            "image": (
                request.build_absolute_uri(product.image.url)
                if product.image and request
                else (product.image.url if product.image else None)
            ),

        }

    # ==========================================
    # INSPECTION SUMMARY
    # ==========================================

    def get_inspection_summary(self, obj):

        return {

            "batch_quantity": (
                obj.batch.planned_quantity
            ),

            "accepted_quantity": (
                obj.accepted_quantity
            ),

            "rejected_quantity": (
                obj.rejected_quantity
            ),

            "rejected_resolution": obj.rejected_resolution,

            "rejected_resolution_display": obj.get_rejected_resolution_display(),

            "rejected_resolution_date": obj.rejected_resolution_date,

            "rejected_resolution_notes": obj.rejected_resolution_notes,

            "resolved_rejected_quantity": obj.resolved_rejected_quantity,

            "remaining_rejected_quantity": obj.remaining_rejected_quantity,

            "shortage_quantity": obj.shortage_quantity,

            "has_rejection_pending_decision": obj.remaining_rejected_quantity > 0,

            "rejection_resolutions": InspectionRejectionResolutionSerializer(
                obj.rejection_resolutions.all(),
                many=True
            ).data,

            "scrap_logs": ScrapLogSerializer(
                obj.scrap_logs.all(),
                many=True
            ).data,

            "total_inspected": (
                obj.total_inspected
            ),

            "completion_percentage": 100,

            "remarks": obj.remarks,

            "inspected_by": (
                str(obj.inspected_by)
                if obj.inspected_by
                else None
            ),

        }

    # ==========================================
    # PACKET SUMMARY
    # ==========================================

    def get_packet_summary(self, obj):

        packets = obj.packets.all()

        return {

            "total_packets": packets.count(),

            "accepted_packed_quantity": (
                obj.accepted_packed_quantity
            ),

            "packed_quantity": (
                obj.packed_quantity
            ),

            "remaining_to_pack": (
                obj.remaining_to_pack
            ),

            "packets": PacketSerializer(

                packets,

                many=True,

                context=self.context,

            ).data,

        }

    # ==========================================
    # WORKFLOW
    # ==========================================

    def get_workflow(self, obj):

        can_create_packets = (

            obj.status == "COMPLETED"

            and

            obj.remaining_to_pack > 0

        )

        return {

            "batch_id": obj.batch.id,

            "status": obj.status,

            "status_display": obj.get_status_display(),

            "can_create_packets": (
                can_create_packets
            ),

            "remaining_to_pack": (
                obj.remaining_to_pack
            ),

            "has_shortage": obj.shortage_quantity > 0,

            "shortage_quantity": obj.shortage_quantity,

            "can_resolve_rejection": (obj.rejected_quantity or 0) > 0 and obj.rejected_resolution == "PENDING_DECISION",

            "rejected_resolution": obj.rejected_resolution,

            "next_action": (

                "CREATE_PACKETS"

                if can_create_packets

                else "VIEW_PACKETS"

            ),

            "next_action_display": (

                "Create Packets"

                if can_create_packets

                else "View Packets"

            ),

        }

    # ==========================================
    # FOOTER
    # ==========================================

    def get_footer(self, obj):

        return {

            "created_at": obj.created_at,

            "updated_at": obj.updated_at,

            "created_by": (

                str(obj.inspected_by)

                if obj.inspected_by

                else None

            ),

            "inspected_by": (

                str(obj.inspected_by)

                if obj.inspected_by

                else None

            ),

        }
    
from rest_framework import serializers

from production.models import ProductionBatch


class InspectionPrefillSerializer(serializers.Serializer):

    batch = serializers.SerializerMethodField()

    job_card = serializers.SerializerMethodField()

    sales_order = serializers.SerializerMethodField()

    customer = serializers.SerializerMethodField()

    product = serializers.SerializerMethodField()

    production = serializers.SerializerMethodField()

    inspection = serializers.SerializerMethodField()

    remaining_for_inspection = serializers.IntegerField(
        read_only=True,
    )

    def get_batch(self, obj):

        return {

            "id": obj.id,

            "batch_number": obj.batch_number,

        }

    def get_job_card(self, obj):

        production = obj.production

        return {

            "id": production.id,

            "job_card_number": production.job_card_number,

        }

    def get_sales_order(self, obj):

        request = obj.production.production_request

        line = request.sales_order_line

        order = line.sales_order if line else None

        return {

            "id": order.id if order else None,

            "order_number": (
                order.order_number
                if order
                else None
            ),

        }

    def get_customer(self, obj):

        request = obj.production.production_request

        line = request.sales_order_line

        order = line.sales_order if line else None

        return {

            "name": (
                str(order.customer)
                if order
                else None
            )

        }

    def get_product(self, obj):

        product = obj.production.product

        sample = getattr(
            product,
            "development_sample",
            None
        )

        return {

            "id": product.id,

            "sr_number": product.sr_number,

            "mid_code": (
                sample.mid_code
                if sample
                else None
            ),

            "product_name": product.product_name,

            "category": product.category,

            "variant": product.size_or_variant,

            "color": product.color,

            "base_unit": product.base_unit,

            "image": (
                product.image.url
                if product.image
                else None
            ),

        }

    def get_production(self, obj):

        return {

            "planned_quantity": obj.planned_quantity,

            "machine_name": obj.machine_name,

            "operator_name": obj.operator_name,

            "shift": obj.shift,

            "start_time": obj.start_time,

            "end_time": obj.end_time,

        }

    def get_inspection(self, obj):

        return {

            "remaining_quantity": obj.remaining_for_inspection,

        }


class PacketSerializer(
    serializers.ModelSerializer
):

    product_name = serializers.CharField(
        source="product.product_name",
        read_only=True
    )

    customer_name = serializers.SerializerMethodField()

    sales_order_number = (
        serializers.SerializerMethodField()
    )

    job_card_number = serializers.CharField(
        source="production.job_card_number",
        read_only=True
    )

    batch_number = serializers.CharField(
        source=
        "inspection.batch.batch_number",
        read_only=True
    )

    batch = serializers.IntegerField(
        source="inspection.batch.id",
        read_only=True
    )
        
    inspection_id = serializers.IntegerField(
        source="inspection.id",
        read_only=True
    )

    packed_quantity = (
        serializers.SerializerMethodField()
    )

    remaining_to_pack = (
        serializers.SerializerMethodField()
    )

    quality_grade_display = serializers.CharField(
        source="get_quality_grade_display",
        read_only=True
    )

    label_data = serializers.ReadOnlyField()

    class Meta:

        model = Packet

        fields = "__all__"

        read_only_fields = [

            "packet_number",

            "allocation_type",

            "sales_order_line",

            "created_at",
        ]

    def validate(
        self,
        data
    ):

        inspection = data["inspection"]

        qty = data["units_in_packet"]

        if qty <= 0:

            raise serializers.ValidationError(

                "Packet quantity must be greater than zero."
            )

        if (
            inspection.remaining_to_pack <= 0
        ):

            raise serializers.ValidationError(

                "This inspection has already been fully packed."
            )

        if (
            qty >
            inspection.remaining_to_pack
        ):

            raise serializers.ValidationError(

                f"Only "
                f"{inspection.remaining_to_pack} "
                f" units remain available for packing."
            )

        return data

    def get_customer_name(
        self,
        obj
    ):

        customer = obj.customer

        return (
            str(customer)
            if customer
            else None
        )

    def get_sales_order_number(
        self,
        obj
    ):

        order = obj.sales_order

        return (
            order.order_number
            if order
            else None
        )

    def get_packed_quantity(
        self,
        obj
    ):

        return (
            obj.inspection
            .packed_quantity
        )

    def get_remaining_to_pack(
        self,
        obj
    ):

        return (
            obj.inspection
            .remaining_to_pack
        )


class ScrapLogSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.product_name", read_only=True)
    sr_number = serializers.CharField(source="product.sr_number", read_only=True)
    batch_number = serializers.CharField(source="batch.batch_number", read_only=True)
    job_card_number = serializers.CharField(source="job_card.job_card_number", read_only=True)
    logged_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ScrapLog
        fields = [
            "id",
            "scrap_number",
            "scrap_date",
            "inspection",
            "batch",
            "batch_number",
            "batch_number_snapshot",
            "job_card",
            "job_card_number",
            "job_card_number_snapshot",
            "production_request",
            "product",
            "product_name",
            "sr_number",
            "product_code_snapshot",
            "quantity",
            "unit_of_measurement",
            "weight_kg",
            "reason",
            "remarks",
            "logged_by",
            "logged_by_name",
            "created_at",
        ]

    def get_logged_by_name(self, obj):
        if not obj.logged_by:
            return None
        return getattr(obj.logged_by, "email", str(obj.logged_by))


class InspectionRejectionResolutionSerializer(serializers.ModelSerializer):
    action_display = serializers.CharField(source="get_action_display", read_only=True)
    resolved_by_name = serializers.SerializerMethodField()
    packet_number = serializers.CharField(source="packet.packet_number", read_only=True)
    scrap_number = serializers.CharField(source="scrap_log.scrap_number", read_only=True)
    weight_kg = serializers.DecimalField(source="scrap_log.weight_kg", max_digits=10, decimal_places=3, read_only=True)

    class Meta:
        model = InspectionRejectionResolution
        fields = [
            "id",
            "inspection",
            "action",
            "action_display",
            "quantity",
            "packet",
            "packet_number",
            "scrap_log",
            "scrap_number",
            "weight_kg",
            "reason",
            "remarks",
            "resolved_by",
            "resolved_by_name",
            "created_at",
        ]
        read_only_fields = fields

    def get_resolved_by_name(self, obj):
        if not obj.resolved_by:
            return None
        return getattr(obj.resolved_by, "email", str(obj.resolved_by))


class PackReservedStockRequestSerializer(serializers.Serializer):
    sales_order_line_id = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
        error_messages={
            "invalid": "sales_order_line_id must be a valid integer.",
            "min_value": "sales_order_line_id must be greater than zero.",
        }
    )
    quantity = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
        error_messages={
            "invalid": "quantity must be a valid integer.",
            "min_value": "quantity must be greater than zero.",
        }
    )
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        default="",
        error_messages={
            "invalid": "reason must be a valid string.",
        }
    )
