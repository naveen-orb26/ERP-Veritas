from core.permissions import RoleAccess
from rest_framework import status

from rest_framework.decorators import action

from rest_framework.response import Response

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from .stock import move_stock

from .models import (

    Warehouse,

    StockLedger,
)

from .serializers import (

    WarehouseSerializer,

    StockLedgerSerializer,

    StockAdjustmentSerializer,
)

# from product_master.models import Product


# =====================================================
# WAREHOUSE VIEWSET
# =====================================================

class WarehouseViewSet(
    ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"

    queryset = (
        Warehouse.objects.all()
        .order_by("warehouse_name")
    )

    serializer_class = (
        WarehouseSerializer
    )

# =====================================================
# STOCK LEDGER VIEWSET
# =====================================================

class StockLedgerViewSet(
    ReadOnlyModelViewSet
):
    """
    The ledger is immutable: entries are written only by the stock engine
    (inventory/stock.py). Opening stock and corrections go through
    POST /api/stock-ledger/adjust/ (manager+), which also updates the store.
    """

    permission_classes = [RoleAccess]
    read_role = "staff"
    action_roles = {"adjust": "manager"}

    @action(detail=False, methods=["post"])
    def adjust(self, request):
        serializer = StockAdjustmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            entry = move_stock(
                warehouse=data["warehouse"],
                material_source=data["material_source"],
                movement_type=data["movement_type"],
                quantity=data["quantity"],
                user=request.user,
                reference_type="ADJUSTMENT",
                remarks=data["remarks"],
            )
        except DjangoValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(StockLedgerSerializer(entry).data, status=status.HTTP_201_CREATED)

    queryset = (
        StockLedger.objects
        .select_related(

            # "product",
    
            "material_source",

            "material_source__raw_material",

            "material_source__vendor",

            "warehouse",

            "created_by",
        )
        .order_by("-movement_date")
    )

    serializer_class = (
        StockLedgerSerializer
    )

    # Reads, plus POST only for the audited `adjust` action (the viewset
    # is read-only, so there is no create/update/delete handler).
    http_method_names = [

        "get",

        "post",

        "head",

        "options",
    ]

    # # -------------------------------------------------
    # # MANUAL STOCK RECEIPT
    # # -------------------------------------------------

    # @action(

    #     detail=False,

    #     methods=["post"],

    #     url_path="manual-receipt"
    # )

    # def manual_receipt(
    #     self,
    #     request,
    # ):

    #     serializer = (
    #         ManualStockMovementSerializer(
    #             data=request.data
    #         )
    #     )

    #     serializer.is_valid(
    #         raise_exception=True
    #     )

    #     warehouse = (
    #         Warehouse.objects.get(
    #             id=serializer.validated_data[
    #                 "warehouse"
    #             ]
    #         )
    #     )

    #     product = (
    #         Product.objects.get(
    #             id=serializer.validated_data[
    #                 "product"
    #             ]
    #         )
    #     )

    #     ledger_entry = (
    #         manual_stock_receipt(

    #             warehouse=warehouse,

    #             product=product,

    #             quantity=serializer.validated_data[
    #                 "quantity"
    #             ],

    #             created_by=request.user,

    #             remarks=serializer.validated_data.get(
    #                 "remarks",
    #                 "",
    #             ),
    #         )
    #     )

    #     return Response(

    #         StockLedgerSerializer(
    #             ledger_entry
    #         ).data,

    #         status=status.HTTP_201_CREATED
    #     )

    # # -------------------------------------------------
    # # MANUAL STOCK ISSUE
    # # -------------------------------------------------

    # @action(

    #     detail=False,

    #     methods=["post"],

    #     url_path="manual-issue"
    # )

    # def manual_issue(
    #     self,
    #     request,
    # ):

    #     serializer = (
    #         ManualStockMovementSerializer(
    #             data=request.data
    #         )
    #     )

    #     serializer.is_valid(
    #         raise_exception=True
    #     )

    #     warehouse = (
    #         Warehouse.objects.get(
    #             id=serializer.validated_data[
    #                 "warehouse"
    #             ]
    #         )
    #     )

    #     product = (
    #         Product.objects.get(
    #             id=serializer.validated_data[
    #                 "product"
    #             ]
    #         )
    #     )

    #     ledger_entry = (
    #         manual_stock_issue(

    #             warehouse=warehouse,

    #             product=product,

    #             quantity=serializer.validated_data[
    #                 "quantity"
    #             ],

    #             created_by=request.user,

    #             remarks=serializer.validated_data.get(
    #                 "remarks",
    #                 "",
    #             ),
    #         )
    #     )

    #     return Response(

    #         StockLedgerSerializer(
    #             ledger_entry
    #         ).data,

    #         status=status.HTTP_201_CREATED
    #     )