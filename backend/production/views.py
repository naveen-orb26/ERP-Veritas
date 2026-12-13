from core.permissions import RoleAccess
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework import status
from rest_framework import viewsets

from core.permissions import IsEmployee

from .models import (
    ProductionRequest,
    Production,
    ProductionBatch,
    BatchStage,
)

from .serializers import (
    ProductionRequestSerializer,
    ProductionSerializer,
    ProductionListSerializer,
    ProductionDetailSerializer,
    ProductionBatchSerializer,
    BatchStageSerializer,
)

from django.core.exceptions import ValidationError

class ProductionRequestViewSet(
    viewsets.ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"

    queryset = (
        ProductionRequest.objects
        .all()
        .order_by("-id")
    )

    serializer_class = ProductionRequestSerializer
    
    def perform_destroy(self, instance):

        if instance.job_cards.exists():

            raise ValidationError(
                "Cannot delete production request "
                "after job cards exist."
            )

        instance.delete()
    
    @action(
    detail=True,
    methods=["post"],
)
    def cancel(
        self,
        request,
        pk=None
    ):

        production_request = self.get_object()

        if production_request.job_cards.exists():

            return Response(

                {
                    "detail":
                        "Production Request cannot be cancelled because Job Cards already exist."
                },

                status=status.HTTP_400_BAD_REQUEST,
            )

        production_request.status = "CANCELLED"

        production_request.save(
            update_fields=["status"]
        )

        return Response(

            {
                "detail":
                    "Production Request cancelled successfully."
            }
        )
            

class ProductionViewSet(
    viewsets.ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"

    def perform_create(self, serializer):

        serializer.save(
            created_by=self.request.user
        )
        
    def get_serializer_class(self):

        if self.action == "list":
            serializer = ProductionListSerializer

        elif self.action == "retrieve":
            serializer = ProductionDetailSerializer

        else:
            serializer = ProductionSerializer

        print(
            f">>> ACTION: {self.action} | SERIALIZER: {serializer.__name__}"
        )

        return serializer

    # Store work on job card materials is data entry (staff+).
    action_roles = {
        "materials": "staff",
        "scale_materials": "staff",
        "issue_suggestion": "staff",
        "issue_materials": "staff",
        "return_materials": "staff",
    }

    def _material_call(self, fn, **kwargs):
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            return Response(fn(self.get_object(), user=self.request.user, **kwargs))
        except DjangoValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        except (TypeError, ValueError, ArithmeticError):
            return Response({"detail": "Enter valid numbers."}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["get"])
    def materials(self, request, pk=None):
        """Recipe vs required vs from-store, issued, to issue, stock and shortage per line."""
        from production import materials as svc
        job_card = self.get_object()
        return Response({
            "job_card": job_card.job_card_number,
            "status": job_card.status,
            "active": job_card.status in svc.ACTIVE_STATUSES,
            "planned_quantity": job_card.planned_quantity,
            "lines": svc.material_rows(job_card),
            "issued_lots": svc.issued_lots(job_card),
        })

    @action(detail=True, methods=["post"], url_path="scale-materials")
    def scale_materials(self, request, pk=None):
        """{anchor: line id, mode: "quantity"|"percent", value: +/-, preview: bool}"""
        from production import materials as svc
        data = request.data
        return self._material_call(
            lambda job_card, user: svc.scale_materials(
                job_card, anchor_id=data.get("anchor"), mode=data.get("mode"),
                value=data.get("value"), user=user, preview=bool(data.get("preview")),
            )
        )

    @action(detail=True, methods=["get"], url_path="issue-suggestion")
    def issue_suggestion(self, request, pk=None):
        from production import materials as svc
        return Response(svc.issue_suggestion(self.get_object()))

    @action(detail=True, methods=["post"], url_path="issue-materials")
    def issue_materials(self, request, pk=None):
        from production import materials as svc
        return self._material_call(
            lambda job_card, user: {"issued": svc.issue_materials(job_card, lines=request.data.get("lines"), user=user)}
        )

    @action(detail=True, methods=["post"], url_path="return-materials")
    def return_materials(self, request, pk=None):
        from production import materials as svc
        return self._material_call(
            lambda job_card, user: {"returned": svc.return_materials(job_card, lines=request.data.get("lines"), user=user)}
        )

    def get_queryset(self):

        queryset = (
            Production.objects
            .select_related(
                "product",
                "production_request",
                "production_request__sales_order_line",
                "production_request__sales_order_line__sales_order",
                "production_request__sales_order_line__sales_order__customer",
            )
            .prefetch_related(
                "batches",
                "batches__inspections",
                "materials",
            )
            .order_by("-created_at")
        )

        sales_order_line = self.request.query_params.get(
            "sales_order_line"
        )

        if sales_order_line:

            queryset = queryset.filter(

                production_request__sales_order_line_id=sales_order_line

            )

        return queryset



from django.db import transaction
from django.utils import timezone

from rest_framework import status
from rest_framework import viewsets

from rest_framework.decorators import action
from rest_framework.response import Response

from core.permissions import IsEmployee

from .models import (
    ProductionBatch,
)

from .serializers import (
    ProductionBatchSerializer,
)


class ProductionBatchViewSet(
    viewsets.ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "staff"

    queryset = (

        ProductionBatch.objects

        .select_related(
            "production",
        )

        .prefetch_related(
            "stages",
        )

        .order_by("-id")
    )

    def get_serializer_class(self):

        if self.action == "retrieve":

            return ProductionBatchSerializer

        return ProductionBatchSerializer

    @action(
        detail=True,
        methods=["post"],
        url_path="start-stage",
    )
    def start_stage(
        self,
        request,
        pk=None,
    ):
        with transaction.atomic():
            try:
                batch = (
                    ProductionBatch.objects
                    .select_for_update()
                    .get(pk=self.get_object().pk)
                )
            except ProductionBatch.DoesNotExist:
                return Response(
                    {"detail": "Batch not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if batch.is_frozen:
                return Response(
                    {
                        "detail": f"Batch {batch.batch_number} is frozen due to production closure ({batch.frozen_reason}) and cannot be started."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if batch.status in [
                "PRODUCTION_COMPLETE",
                "INSPECTION_COMPLETE",
                "PACKING_COMPLETE",
                "COMPLETED",
            ]:
                return Response(
                    {
                        "detail":
                            "Production has already been completed."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            active_stage = (
                batch.stages
                .select_for_update()
                .filter(
                    status="IN_PROGRESS"
                )
                .first()
            )

            if active_stage:
                return Response(
                    {
                        "detail":
                            "A stage is already in progress."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            stage = (
                batch.stages
                .select_for_update()
                .filter(
                    status="PENDING"
                )
                .order_by("sequence")
                .first()
            )

            if not stage:
                return Response(
                    {
                        "detail":
                            "No pending stage."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            stage.status = "IN_PROGRESS"
            if not stage.started_at:
                stage.started_at = timezone.now()
            stage.save()

            if batch.status == "PLANNED":
                batch.status = "IN_PROGRESS"
                if not batch.start_time:
                    batch.start_time = timezone.now()
                batch.save(
                    update_fields=[
                        "status",
                        "start_time",
                    ]
                )

            from .workflow import update_production_workflow
            update_production_workflow(batch)

            batch.refresh_from_db()

            return Response(
                ProductionBatchSerializer(
                    batch,
                    context={
                        "request": request
                    }
                ).data
            )

    @action(
        detail=True,
        methods=["post"],
        url_path="complete-stage",
    )
    def complete_stage(
        self,
        request,
        pk=None,
    ):
        with transaction.atomic():
            try:
                batch = (
                    ProductionBatch.objects
                    .select_for_update()
                    .get(pk=self.get_object().pk)
                )
            except ProductionBatch.DoesNotExist:
                return Response(
                    {"detail": "Batch not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if batch.is_frozen:
                return Response(
                    {
                        "detail": f"Batch {batch.batch_number} is frozen due to production closure ({batch.frozen_reason}) and stage progress is blocked."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            stage = (
                batch.stages
                .select_for_update()
                .filter(
                    status="IN_PROGRESS"
                )
                .order_by("sequence")
                .first()
            )

            if not stage:
                return Response(
                    {
                        "detail":
                            "No active stage."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            stage.status = "COMPLETED"
            stage.completed_at = timezone.now()
            stage.save()

            pending_exists = (
                batch.stages
                .select_for_update()
                .filter(
                    status="PENDING"
                )
                .exists()
            )

            if not pending_exists:
                batch.status = "PRODUCTION_COMPLETE"
                if not batch.end_time:
                    batch.end_time = timezone.now()
                batch.save(
                    update_fields=[
                        "status",
                        "end_time",
                    ]
                )

            from .workflow import update_production_workflow
            update_production_workflow(batch)

            batch.refresh_from_db()

            return Response(
                ProductionBatchSerializer(
                    batch,
                    context={
                        "request": request
                    }
                ).data
            )

class BatchStageViewSet(
    viewsets.ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "staff"

    queryset = (

        BatchStage.objects

        .select_related(
            "batch"
        )

        .order_by(
            "batch_id",
            "sequence",
        )
    )

    serializer_class = (
        BatchStageSerializer
    )