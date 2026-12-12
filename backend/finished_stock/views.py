from core.permissions import RoleAccess
from packing.serializers import PackReservedStockRequestSerializer

from packing.services import pack_reserved_stock_packet_service

from rest_framework import viewsets, status

from rest_framework.decorators import action

from rest_framework.response import Response

from django.core.exceptions import ValidationError



from core.permissions import IsEmployee



from .models import (

    FinishedStockPacket,

    FinishedStockMovement,

)



from .serializers import (

    FinishedStockPacketSerializer,

    FinishedStockMovementSerializer,

    StockAllocationRequestSerializer,

)



from .services import allocate_stock_packet_to_order_service





class FinishedStockPacketViewSet(

    viewsets.ReadOnlyModelViewSet

):



    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"
    action_roles = {
        "allocate_to_order": "manager",
        "pack_reserved": "staff",
        "send_to_rework": "manager",
    }

    queryset = (

        FinishedStockPacket.objects

        .select_related(

            "packet",

            "packet__inspection",

            "packet__inspection__batch",

            "packet__inspection__batch__production",

        )

        .order_by("-id")

    )



    serializer_class = (

        FinishedStockPacketSerializer

    )



    @action(detail=True, methods=["post"], url_path="allocate")

    def allocate_to_order(self, request, pk=None):

        stock_packet = self.get_object()

        serializer = StockAllocationRequestSerializer(data=request.data)

        if not serializer.is_valid():

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)



        validated = serializer.validated_data

        line_id = validated["sales_order_line_id"]

        quantity = validated.get("quantity")

        reason = validated.get("reason", "")

        try:

            allocated = allocate_stock_packet_to_order_service(

                packet_id=stock_packet.packet_id,

                sales_order_line_id=line_id,

                quantity=quantity,

                user=request.user if request.user.is_authenticated else None,

                reason=reason,

            )

            allocated.refresh_from_db()

            return Response(FinishedStockPacketSerializer(allocated.stock_entry).data)

        except ValidationError as e:

            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))

            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)



    @action(detail=True, methods=["post"], url_path="pack")

    def pack_reserved(self, request, pk=None):

        stock_packet = self.get_object()

        serializer = PackReservedStockRequestSerializer(data=request.data)

        if not serializer.is_valid():

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)



        validated = serializer.validated_data

        line_id = validated.get("sales_order_line_id")

        quantity = validated.get("quantity")

        reason = validated.get("reason", "")

        try:

            packed_packet = pack_reserved_stock_packet_service(

                packet_id=stock_packet.packet_id,

                sales_order_line_id=line_id,

                quantity=quantity,

                user=request.user if request.user.is_authenticated else None,

                reason=reason,

            )

            packed_packet.refresh_from_db()

            return Response(FinishedStockPacketSerializer(packed_packet.stock_entry).data, status=status.HTTP_200_OK)

        except ValidationError as e:

            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))

            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)






    @action(detail=True, methods=["post"], url_path="rework")
    def send_to_rework(self, request, pk=None):
        stock_packet = self.get_object()
        data = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        data["source_packet_id"] = stock_packet.packet_id
        serializer = CreateStockReworkRequestSerializer(data=data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        v = serializer.validated_data
        try:
            rework_op = create_stock_rework_operation_service(
                packet_id=stock_packet.packet_id,
                input_quantity=v["input_quantity"],
                target_product_id=v.get("target_product_id"),
                destination_sales_order_line_id=v.get("destination_sales_order_line_id"),
                reason=v.get("reason", ""),
                remarks=v.get("remarks", ""),
                user=request.user if request.user.is_authenticated else None,
            )
            rework_op.refresh_from_db()
            return Response(StockReworkOperationSerializer(rework_op).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)


class FinishedStockMovementViewSet(

    viewsets.ReadOnlyModelViewSet

):



    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"

    queryset = (

        FinishedStockMovement.objects

        .select_related("product")

        .order_by("-id")

    )



    serializer_class = (

        FinishedStockMovementSerializer

    )




from .models import StockReworkOperation
from .serializers import (
    StockReworkOperationSerializer,
    CreateStockReworkRequestSerializer,
    RecordProcessLossRequestSerializer,
    CompleteReworkQCRequestSerializer,
    CancelReworkRequestSerializer,
)
from .services import (
    create_stock_rework_operation_service,
    record_rework_process_loss_service,
    complete_rework_qc_and_generate_stock_service,
    cancel_stock_rework_operation_service,
    get_rework_lineage_service,
)


class StockReworkOperationViewSet(viewsets.ModelViewSet):
    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"
    action_roles = {
        "record_loss": "staff",
        "complete_qc": "staff",
        "lineage": "staff",
    }

    http_method_names = ["get", "post", "head", "options"]
    queryset = (
        StockReworkOperation.objects
        .select_related(
            "source_packet",
            "target_product",
            "destination_sales_order_line",
            "destination_sales_order_line__sales_order",
            "rework_job_card",
            "reinspection",
            "created_by",
        )
        .order_by("-id")
    )
    serializer_class = StockReworkOperationSerializer

    def create(self, request, *args, **kwargs):
        serializer = CreateStockReworkRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        v = serializer.validated_data
        try:
            rework_op = create_stock_rework_operation_service(
                packet_id=v["source_packet_id"],
                input_quantity=v["input_quantity"],
                target_product_id=v.get("target_product_id"),
                destination_sales_order_line_id=v.get("destination_sales_order_line_id"),
                reason=v.get("reason", ""),
                remarks=v.get("remarks", ""),
                user=request.user if request.user.is_authenticated else None,
            )
            rework_op.refresh_from_db()
            return Response(StockReworkOperationSerializer(rework_op).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="record-loss")
    def record_loss(self, request, pk=None):
        rework_op = self.get_object()
        serializer = RecordProcessLossRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        v = serializer.validated_data
        try:
            updated_op = record_rework_process_loss_service(
                rework_operation_id=rework_op.id,
                loss_quantity=v["loss_quantity"],
                reason=v.get("reason", ""),
                weight_kg=v.get("weight_kg"),
                user=request.user if request.user.is_authenticated else None,
            )
            updated_op.refresh_from_db()
            return Response(StockReworkOperationSerializer(updated_op).data, status=status.HTTP_200_OK)
        except ValidationError as e:
            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="complete-qc")
    def complete_qc(self, request, pk=None):
        rework_op = self.get_object()
        serializer = CompleteReworkQCRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        v = serializer.validated_data
        try:
            completed_op = complete_rework_qc_and_generate_stock_service(
                rework_operation_id=rework_op.id,
                accepted_quantity=v["accepted_quantity"],
                rejected_quantity=v["rejected_quantity"],
                inspection_remarks=v.get("remarks", ""),
                units_per_packet=v.get("units_per_packet"),
                user=request.user if request.user.is_authenticated else None,
            )
            completed_op.refresh_from_db()
            return Response(StockReworkOperationSerializer(completed_op).data, status=status.HTTP_200_OK)
        except ValidationError as e:
            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel_operation(self, request, pk=None):
        rework_op = self.get_object()
        serializer = CancelReworkRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        v = serializer.validated_data
        try:
            cancelled_op = cancel_stock_rework_operation_service(
                rework_operation_id=rework_op.id,
                reason=v.get("reason", ""),
                user=request.user if request.user.is_authenticated else None,
            )
            cancelled_op.refresh_from_db()
            return Response(StockReworkOperationSerializer(cancelled_op).data, status=status.HTTP_200_OK)
        except ValidationError as e:
            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["get"], url_path="lineage")
    def lineage(self, request, pk=None):
        try:
            data = get_rework_lineage_service(rework_operation_id=pk)
            return Response(data, status=status.HTTP_200_OK)
        except ValidationError as e:
            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)
