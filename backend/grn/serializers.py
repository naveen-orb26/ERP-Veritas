from django.db import transaction

from core.permissions import can_see_prices

from purchases.models import PurchaseOrder
from rest_framework import serializers

from django.core.exceptions import (
    ValidationError
)

from .models import (
    GRN,
    GRNLine,
)

from raw_materials.units import conversion_factor, convert

from .services import RECEIVABLE_PO_STATUSES


# =====================================================
# GRN LINE
# =====================================================

class GRNLineSerializer(

    serializers.ModelSerializer
):

    # Optional on input: staff cannot see prices, so the cost is taken from
    # the purchase order line (see GRNCreateUpdateSerializer).
    unit_cost = serializers.DecimalField(
        max_digits=18,
        decimal_places=4,
        required=False,
        allow_null=True,
    )

    material_name = serializers.CharField(

        source=(
            "material_source"
            ".raw_material"
            ".material_name"
        ),

        read_only=True
    )


    chemical_identity = serializers.CharField(

        source=(
            "material_source"
            ".raw_material"
            ".chemical_identity"
        ),

        read_only=True
    )
        
    material_code = serializers.CharField(

        source=(
            "material_source"
            ".raw_material"
            ".material_code"
        ),

        read_only=True
    )

    sm_code = serializers.CharField(

        source=(
            "material_source"
            ".sm_code"
        ),

        read_only=True
    )

    vendor_name = serializers.CharField(

        source=(
            "material_source"
            ".vendor"
            ".vendor_name"
        ),

        read_only=True
    )

    warehouse_name = serializers.CharField(

        source="warehouse.warehouse_name",

        read_only=True
    )

    class Meta:

        model = GRNLine

        fields = [

            "id",

            "warehouse",

            "material_source",

            "material_name",

            "chemical_identity",

            "material_code",

            "sm_code",

            "vendor_name",

            "received_quantity",

            "received_unit",

            "unit_cost",

            "tax_percent",

            "tax_amount",

            "line_total",

            "batch_reference",

            "remarks",

            "warehouse_name",
        ]


# =====================================================
# GRN LIST
# =====================================================

class GRNListSerializer(

    serializers.ModelSerializer
):

    vendor_name = serializers.CharField(

        source="vendor.vendor_name",

        read_only=True
    )

    purchase_order_number = serializers.CharField(
        source="purchase_order.po_number",
        read_only=True
    )
        
    class Meta:

        model = GRN

        fields = [

            "id",

            "purchase_order_number",

            "grn_number",

            "vendor",

            "vendor_name",

            "invoice_number",

            "po_number",

            "status",

            "received_at",
        ]


# =====================================================
# GRN DETAIL
# =====================================================

class GRNDetailSerializer(

    serializers.ModelSerializer
):

    vendor_name = serializers.CharField(

        source="vendor.vendor_name",

        read_only=True
    )

    purchase_order_number = serializers.CharField(
        source="purchase_order.po_number",
        read_only=True
        )

    lines = GRNLineSerializer(

        many=True,

        read_only=True
    )

    class Meta:

        model = GRN

        fields = [

            "id",

            "purchase_order",

            "purchase_order_number",

            "grn_number",

            "vendor",

            "vendor_name",

            "po_number",

            "invoice_number",

            "invoice_date",

            "received_by",

            "status",

            "remarks",

            "received_at",

            "created_at",

            "updated_at",

            "lines",
        ]


# =====================================================
# GRN CREATE / UPDATE
# =====================================================

class GRNCreateUpdateSerializer(

    serializers.ModelSerializer
):

    purchase_order = serializers.PrimaryKeyRelatedField(

        queryset = PurchaseOrder.objects.all(),
        required=False,
        allow_null=True,
    )
        
    lines = GRNLineSerializer(

        many=True
    )

    class Meta:

        model = GRN

        fields = [

            "id",

            "purchase_order",

            "vendor",

            "po_number",

            "invoice_number",

            "invoice_date",

            "status",

            "received_by",

            "remarks",

            "lines",
        ]
    # Status changes only through the approve/cancel actions (manager+),
    # which also move stock. It was previously writable here.
    status = serializers.CharField(read_only=True)

    def _validate_receipt(self, attrs):
        """Edge cases checked before anything is saved."""
        instance = getattr(self, "instance", None)
        if instance is not None and instance.status != "DRAFT":
            raise serializers.ValidationError(
                "Only a draft GRN can be edited. Cancel an approved GRN and record a new one."
            )

        purchase_order = attrs.get("purchase_order", instance.purchase_order if instance else None)
        vendor = attrs.get("vendor", instance.vendor if instance else None)
        if purchase_order is not None:
            if purchase_order.status not in RECEIVABLE_PO_STATUSES:
                raise serializers.ValidationError(
                    f"Purchase order {purchase_order.po_number} is {purchase_order.status}; "
                    "goods can be received only against an approved, not fully received PO."
                )
            if vendor is not None and vendor.pk != purchase_order.vendor_id:
                raise serializers.ValidationError("The GRN vendor must be the purchase order's vendor.")

        lines = attrs.get("lines")
        if lines is not None and not lines:
            raise serializers.ValidationError("Add at least one received line.")
        for line in lines or []:
            source = line["material_source"]
            material = source.raw_material
            if vendor is not None and source.vendor_id != vendor.pk:
                raise serializers.ValidationError(f"{source.sm_code} belongs to a different vendor.")
            warehouse = line.get("warehouse")
            if warehouse is not None and (warehouse.warehouse_type != "RAW_MATERIAL" or not warehouse.is_active):
                raise serializers.ValidationError(
                    f"{warehouse.warehouse_code} is not an active raw material store."
                )
            unit = line.get("received_unit") or material.base_unit
            try:
                conversion_factor(unit, material.base_unit, material)
            except ValidationError as exc:
                raise serializers.ValidationError(f"{source.sm_code}: {' '.join(exc.messages)}")
            if line.get("received_quantity") is not None and line["received_quantity"] <= 0:
                raise serializers.ValidationError(f"{source.sm_code}: received quantity must be greater than zero.")

    def validate(self, attrs):

        self._validate_receipt(attrs)

        lines = attrs.get(
            "lines",
            []
        )

        material_tracker = set()

        duplicate_materials = []

        for line in lines:

            material_source = (
                line["material_source"]
            )

            if (
                material_source.id
                in material_tracker
            ):

                duplicate_materials.append(

                    material_source.sm_code
                )

            material_tracker.add(
                material_source.id
            )

        if duplicate_materials:

            raise serializers.ValidationError(

                "Duplicate material "
                "sources found: "
                f"{', '.join(duplicate_materials)}"
            )


        purchase_order = attrs.get(
            "purchase_order"
        )

        if purchase_order:

            for line in lines:

                try:

                    po_line = (
                        purchase_order.lines.get(
                            material_source=
                            line["material_source"]
                        )
                    )

                except Exception:

                    raise serializers.ValidationError(

                        f"Material "
                        f"{line['material_source']}"
                        f" does not exist in "
                        f"selected Purchase Order."
                    )

                # Compare in the PO line's unit (the GRN may use another).
                material = line["material_source"].raw_material
                po_unit = po_line.unit or material.base_unit
                received_unit = line.get("received_unit") or material.base_unit
                try:
                    received_qty = convert(line["received_quantity"], received_unit, po_unit, material)
                except ValidationError as exc:
                    raise serializers.ValidationError(" ".join(exc.messages))

                if received_qty > po_line.pending_quantity:

                    raise serializers.ValidationError(
                        f"Cannot receive {received_qty.normalize()} {po_unit}: only "
                        f"{po_line.pending_quantity.normalize()} {po_unit} remaining on "
                        f"{purchase_order.po_number}."
                    )

        self._apply_role_rules(attrs)

        return attrs

    def _apply_role_rules(self, attrs):
        """
        Staff record what was received; costs and approval stay with
        managers (P2-A). Costs come from the purchase order line.
        """
        request = self.context.get("request")
        user = getattr(request, "user", None)
        is_staff_role = (
            user is not None
            and user.is_authenticated
            and not can_see_prices(user)
        )
        instance = getattr(self, "instance", None)

        if is_staff_role:
            if instance is not None and instance.status != "DRAFT":
                raise serializers.ValidationError(
                    "Only a manager can change a GRN that is no longer a draft."
                )
            # Approval goes through POST /api/grns/{id}/approve/ (manager+).
            attrs.pop("status", None)

        purchase_order = attrs.get("purchase_order") or (
            instance.purchase_order if instance is not None else None
        )
        po_costs = {}
        if purchase_order:
            po_costs = {
                line.material_source_id: line.unit_cost
                for line in purchase_order.lines.all()
            }

        for line in attrs.get("lines", []):
            if is_staff_role or line.get("unit_cost") is None:
                cost = po_costs.get(line["material_source"].id)
                if cost is None:
                    if is_staff_role:
                        raise serializers.ValidationError(
                            f"{line['material_source'].sm_code} is not on a purchase order; "
                            "a manager must enter its cost."
                        )
                    line.pop("unit_cost", None)
                else:
                    line["unit_cost"] = cost

    @transaction.atomic
    def create(self, validated_data):

        lines_data = (
            validated_data.pop(
                "lines"
            )
        )

        validated_data["status"] = (
            "DRAFT"
        )
                
        grn = GRN.objects.create(

            **validated_data
        )

        for line_data in lines_data:

            GRNLine.objects.create(

                grn=grn,

                **line_data
            )  

        return grn

    @transaction.atomic
    def update(self, instance, validated_data):
        # Only drafts reach here (see _validate_receipt); stock is untouched
        # until approval.
        lines_data = validated_data.pop("lines", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if lines_data is not None:
            instance.lines.all().delete()
            for line_data in lines_data:
                GRNLine.objects.create(grn=instance, **line_data)
        return instance
