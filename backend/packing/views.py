from core.permissions import RoleAccess
from rest_framework import viewsets

from rest_framework.decorators import action

from rest_framework.response import Response

from rest_framework import status

from django.db import models, transaction



from django.utils import timezone

from django.core.exceptions import ValidationError



from core.permissions import IsEmployee



from .services import (

    pack_reserved_stock_packet_service,

    resolve_inspection_rejection,

    create_packet_service,

)



from .models import (

    Inspection,

    Packet,

    ScrapLog,

)



from .serializers import (

    PackReservedStockRequestSerializer,

    PacketSerializer,

    InspectionCreateSerializer,

    InspectionDetailSerializer,

    InspectionListSerializer,

    ScrapLogSerializer,

)





class InspectionViewSet(

    viewsets.ModelViewSet

):



    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "staff"

    queryset = (



        Inspection.objects



        .select_related(



            "batch",



            "batch__production",



            "batch__production__product",



            "batch__production__production_request",



            "batch__production__production_request__sales_order_line",



            "batch__production__production_request__sales_order_line__sales_order",



            "batch__production__production_request__sales_order_line__sales_order__customer",



            "inspected_by",



        )



        .prefetch_related(

            "packets",

            "scrap_logs",

        )



        .order_by("-created_at")



    )

    def list(self, request, *args, **kwargs):

        print("Inspection Count:", Inspection.objects.count())

        return super().list(request, *args, **kwargs)



    def get_serializer_class(self):



        if self.action == "list":



            return InspectionListSerializer



        elif self.action == "retrieve":



            return InspectionDetailSerializer



        return InspectionCreateSerializer





    @action(

        detail=False,

        methods=["get"],

        url_path="by-batch"

    )

    def by_batch(

        self,

        request,

    ):



        batch_id = request.GET.get("batch")



        try:



            inspection = Inspection.objects.get(

                batch_id=batch_id

            )



        except Inspection.DoesNotExist:



            return Response(

                {

                    "detail": "Inspection not found."

                },

                status=404,

            )



        serializer = self.get_serializer(

            inspection

        )



        return Response(

            serializer.data

        )



    @action(

        detail=True,

        methods=["post"],

        url_path="resolve-rejection"

    )

    def resolve_rejection(

        self,

        request,

        pk=None,

    ):

        inspection = self.get_object()

        resolution_action = request.data.get("action", "SCRAP")

        raw_quantity = request.data.get("quantity")

        reason = request.data.get("reason", "")

        remarks = request.data.get("remarks", "")

        raw_weight = request.data.get("weight_kg")

        if raw_weight is None:

            raw_weight = request.data.get("weight")



        # Explicitly enforce SCRAP-only for new resolutions

        if resolution_action != "SCRAP":

            if resolution_action == "MOVE_TO_STOCK":

                return Response(

                    {"detail": ["Under Phase 3B rules, new rejection resolutions must be SCRAP. Moving rejections to stock (MOVE_TO_STOCK) is no longer permitted."]},

                    status=status.HTTP_400_BAD_REQUEST,

                )

            return Response(

                {"detail": [f"Invalid action '{resolution_action}'. Only 'SCRAP' is permitted."]},

                status=status.HTTP_400_BAD_REQUEST,

            )



        try:

            quantity = int(raw_quantity) if raw_quantity is not None else None

        except (ValueError, TypeError):

            return Response(

                {"detail": ["Quantity must be a valid positive integer."]},

                status=status.HTTP_400_BAD_REQUEST,

            )



        weight_kg = None

        if raw_weight is not None and str(raw_weight).strip() != "":

            try:

                from decimal import Decimal

                weight_kg = Decimal(str(raw_weight))

                if weight_kg < 0:

                    return Response(

                        {"detail": ["Weight in kg cannot be negative."]},

                        status=status.HTTP_400_BAD_REQUEST,

                    )

            except Exception:

                return Response(

                    {"detail": ["Weight must be a valid decimal number."]},

                    status=status.HTTP_400_BAD_REQUEST,

                )



        try:

            resolution = resolve_inspection_rejection(

                inspection_id=inspection.id,

                action="SCRAP",

                quantity=quantity,

                reason=reason,

                remarks=remarks,

                weight_kg=weight_kg,

                user=request.user if request.user.is_authenticated else None,

            )

        except ValidationError as e:

            return Response(

                {"detail": e.messages if hasattr(e, "messages") else str(e)},

                status=status.HTTP_400_BAD_REQUEST,

            )

        except Exception as e:

            return Response(

                {"detail": str(e)},

                status=status.HTTP_400_BAD_REQUEST,

            )



        inspection.refresh_from_db()



        response_data = {

            "detail": f"Successfully scrapped {resolution.quantity} units.",

            "resolution_id": resolution.id,

            "action": resolution.action,

            "resolved_quantity": resolution.quantity,

            "scrapped_quantity": resolution.quantity,

            "scrap_number": resolution.scrap_log.scrap_number if resolution.scrap_log else None,

            "scrap_log_id": resolution.scrap_log.id if resolution.scrap_log else None,

            "weight_kg": str(resolution.scrap_log.weight_kg) if resolution.scrap_log and resolution.scrap_log.weight_kg is not None else None,

            "remaining_rejected_quantity": inspection.remaining_rejected_quantity,

            "overall_status": inspection.rejected_resolution,

            "resolution": inspection.rejected_resolution,

        }



        return Response(response_data, status=status.HTTP_200_OK)







from rest_framework import status

from rest_framework.response import Response

from rest_framework.views import APIView



from production.models import ProductionBatch



from .serializers import InspectionPrefillSerializer





class InspectionPrefillView(APIView):



    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "staff"

    def get(self, request):



        batch_id = request.query_params.get("batch")



        if not batch_id:



            return Response(



                {



                    "detail": "batch query parameter is required."



                },



                status=status.HTTP_400_BAD_REQUEST,



            ) 



        try:



            batch = ProductionBatch.objects.select_related(



                "production",



                "production__product",



                "production__production_request",



                "production__production_request__sales_order_line",



                "production__production_request__sales_order_line__sales_order",



                "production__production_request__sales_order_line__sales_order__customer",



            ).get(pk=batch_id)



        except ProductionBatch.DoesNotExist:



            return Response(



                {



                    "detail": "Batch not found."



                },



                status=status.HTTP_404_NOT_FOUND,



            )



        if batch.inspections.exists():



            return Response(

                {

                    "detail": "Inspection already exists for this batch."

                },

                status=status.HTTP_400_BAD_REQUEST,

            )



        if batch.status != "PRODUCTION_COMPLETE":

            return Response(

                {"detail": "Batch is not ready for inspection."},

                status=status.HTTP_400_BAD_REQUEST,

            )

                

        serializer = InspectionPrefillSerializer(batch)



        return Response(serializer.data)

    



class PacketViewSet(

    viewsets.ModelViewSet

):



    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "staff"
    action_roles = {
        "send_to_rework": "manager",
    }

    queryset = (



        Packet.objects



        .select_related(



            "inspection",



            "inspection__batch",



            "inspection__batch__production",



            "inspection__batch__production__product",



            "inspection__batch__production__production_request",



            "sales_order_line",



            "sales_order_line__sales_order",



            "sales_order_line__sales_order__customer",

        )



        .order_by("-id")

    )



    serializer_class = (

        PacketSerializer

    )

    def create(self, request, *args, **kwargs):
        return Response(
            {
                "detail": "Direct packet creation via raw POST is not permitted. "
                          "Packets must be generated through the approved '/api/packets/generate/' endpoint."
            },
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    @action(

        detail=False,

        methods=["post"],

        url_path="generate"

    )

    @transaction.atomic

    def generate_packets(

        self,

        request

    ):



        inspection_id = request.data.get(

            "inspection"

        )



        if not inspection_id:

            return Response(

                {

                    "detail": "inspection query parameter or field is required."

                },

                status=status.HTTP_400_BAD_REQUEST,

            )



        try:

            inspection = (

                Inspection.objects

                .select_for_update()

                .select_related("batch", "batch__production", "batch__production__product")

                .get(id=inspection_id)

            )

        except Inspection.DoesNotExist:

            return Response(

                {

                    "detail": "Inspection not found."

                },

                status=status.HTTP_404_NOT_FOUND

            )



        product = inspection.product



        units_per_packet = request.data.get(

            "units_per_packet"

        )



        if units_per_packet:

            units_per_packet = int(

                units_per_packet

            )

        else:

            units_per_packet = (

                product.default_units_per_packet

            )



        if not units_per_packet or units_per_packet <= 0:

            return Response(

                {

                    "detail":

                        "Units per packet must be configured or specified as a positive number."

                },

                status=status.HTTP_400_BAD_REQUEST,

            )



        remaining = (

            inspection.remaining_to_pack

        )



        if remaining <= 0:

            return Response(

                {

                    "detail":

                    "This inspection has already been fully packed."

                },

                status=status.HTTP_400_BAD_REQUEST

            )



        # Cap generation for Sales Orders to unambiguous required quantity if commercial excess not approved

        req = inspection.production_request

        line = req.sales_order_line if req and req.source_type == "SALES_ORDER" else None



        if line:

            target_qty = line.agreed_fulfilment_quantity or line.quantity

            existing_order_packed = Packet.objects.filter(

                sales_order_line=line,

                allocation_type="ORDER",

            ).aggregate(s=models.Sum("units_in_packet"))["s"] or 0



            unambiguous_order_remaining = max(0, target_qty - existing_order_packed)



            if unambiguous_order_remaining <= 0:

                return Response(

                    {

                        "detail": (

                            f"All {target_qty} units required for Sales Order {line.sales_order.order_number} "

                            f"have already been packed as ORDER packets. "

                            f"Remaining {remaining} inspection units represent surplus pending a commercial decision "

                            f"(Option A to approve excess or Option B to retain as finished stock)."

                        )

                    },

                    status=status.HTTP_400_BAD_REQUEST,

                )



            remaining = min(remaining, unambiguous_order_remaining)



        packets_created = []



        while remaining > 0:

            qty = min(

                units_per_packet,

                remaining,

            )



            packet = create_packet_service(

                inspection=inspection,

                units_in_packet=qty,

                is_partial_packet=(

                    qty < units_per_packet

                ),

            )



            packets_created.append(

                packet.id

            )



            remaining -= qty



        # If fully packed, cascade status to batch, Job Card and Production Request

        if inspection.remaining_to_pack == 0:

            batch = inspection.batch

            if batch.packing_completed and batch.status != "PACKING_COMPLETE":

                batch.status = "PACKING_COMPLETE"

                batch.save(update_fields=["status"])

                from production.workflow import update_job_card_status, update_production_request_status

                update_job_card_status(batch.production)

                if batch.production.production_request:

                    update_production_request_status(batch.production.production_request)



        if line:

            from sales.services import evaluate_sales_order_line_reconciliation

            evaluate_sales_order_line_reconciliation(line)



        return Response(

            {

                "packets_created":

                    len(

                        packets_created

                    ),

                "packet_ids":

                    packets_created,

                "total_quantity":

                    inspection.packed_quantity,

            },

            status=status.HTTP_201_CREATED

        )



    @action(

        detail=True,

        methods=["post"],

        url_path="pack-reserved"

    )

    def pack_reserved(self, request, pk=None):

        packet = self.get_object()

        serializer = PackReservedStockRequestSerializer(data=request.data)

        if not serializer.is_valid():

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)



        validated = serializer.validated_data

        line_id = validated.get("sales_order_line_id")

        quantity = validated.get("quantity")

        reason = validated.get("reason", "")

        try:

            packed_packet = pack_reserved_stock_packet_service(

                packet_id=packet.id,

                sales_order_line_id=line_id,

                quantity=quantity,

                user=request.user if request.user.is_authenticated else None,

                reason=reason,

            )

            packed_packet.refresh_from_db()

            return Response(PacketSerializer(packed_packet).data, status=status.HTTP_200_OK)

        except ValidationError as e:

            msg = e.message if hasattr(e, "message") else (e.messages if hasattr(e, "messages") else str(e))

            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)






    @action(
        detail=True,
        methods=["post"],
        url_path="rework"
    )
    def send_to_rework(self, request, pk=None):
        packet = self.get_object()
        from finished_stock.serializers import CreateStockReworkRequestSerializer, StockReworkOperationSerializer
        from finished_stock.services import create_stock_rework_operation_service

        data = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        data["source_packet_id"] = packet.id
        serializer = CreateStockReworkRequestSerializer(data=data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        v = serializer.validated_data
        try:
            rework_op = create_stock_rework_operation_service(
                packet_id=packet.id,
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


class ScrapLogViewSet(

    viewsets.ReadOnlyModelViewSet

):



    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "staff"

    queryset = (

        ScrapLog.objects

        .select_related("inspection", "batch", "job_card", "production_request", "product", "logged_by")

        .order_by("-created_at")

    )



    serializer_class = (

        ScrapLogSerializer

    )



    def get_queryset(self):

        qs = super().get_queryset()

        product_id = self.request.query_params.get("product")

        batch_id = self.request.query_params.get("batch")

        inspection_id = self.request.query_params.get("inspection")

        job_card_id = self.request.query_params.get("job_card")

        if product_id:

            qs = qs.filter(product_id=product_id)

        if batch_id:

            qs = qs.filter(batch_id=batch_id)

        if inspection_id:

            qs = qs.filter(inspection_id=inspection_id)

        if job_card_id:

            qs = qs.filter(job_card_id=job_card_id)

        return qs

