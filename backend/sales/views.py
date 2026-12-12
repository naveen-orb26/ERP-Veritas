from core.permissions import RoleAccess
from rest_framework import viewsets

from rest_framework.permissions import (
    IsAuthenticated
)

from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Exists, OuterRef


from .models import SalesOrder

from .serializers import (

    SalesOrderListSerializer,

    SalesOrderDetailSerializer,

    SalesOrderCreateUpdateSerializer,

    DispatchPreviewSerializer,

    SalesOrderLineSerializer,

    SalesOrderOverviewSerializer,

    ProductionRequest,

)
    
from .models import SalesOrderLine



class SalesOrderViewSet(

    viewsets.ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"
    action_roles = {
        "confirm": "manager",
        "hold": "manager",
        "resume": "manager",
        "cancel": "manager",
        "mark_in_production": "staff",
        "mark_qc_pending": "staff",
        "mark_ready_dispatch": "staff",
    }

    queryset = (
        SalesOrder.objects
        .select_related(
            "customer",
            "created_by"
        )
        .prefetch_related(
            "lines"
        )
        .order_by("-id")
    )

    # =================================================
    # SERIALIZER SWITCHING
    # =================================================

    def get_serializer_class(self):

        if self.action == "list":

            return (
                SalesOrderListSerializer
            )

        if self.action == "overview":

            return (
                SalesOrderOverviewSerializer
            )

        if self.action == "retrieve":

            return (
                SalesOrderDetailSerializer
            )

        return (
            SalesOrderCreateUpdateSerializer
        )

    # =================================================
    # STATUS ACTIONS
    # =================================================

    @action(
        detail=True,
        methods=["post"]
    )
    def confirm(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        if order.status != "DRAFT":

            return Response({

                "detail":
                    "Only draft orders "
                    "can be confirmed."
            }, status=400)

        order.status = "CONFIRMED"

        order.save(
            update_fields=["status"]
        )

        return Response({

            "detail":
                "Sales order confirmed."
        })

    @action(
        detail=True,
        methods=["post"]
    )
    def hold(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        if order.status in [

            "CANCELLED",

            "CLOSED"
        ]:

            return Response({

                "detail":
                    "Closed or cancelled "
                    "orders cannot be "
                    "put on hold."
            }, status=400)

        order.status = "ON_HOLD"

        order.save(
            update_fields=["status"]
        )

        return Response({

            "detail":
                "Sales order put on hold."
        })


    @action(
        detail=True,
        methods=["post"]
    )
    def resume(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        if order.status != "ON_HOLD":

            return Response({

                "detail":
                    "Only orders on hold "
                    "can be resumed."

            }, status=400)

        order.status = "DRAFT"

        order.save(
            update_fields=["status"]
        )

        return Response({

            "detail":
                "Sales order resumed."

        })



    @action(
        detail=True,
        methods=["post"]
    )
    def cancel(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        if order.status == "DISPATCHED":

            return Response({

                "detail":
                    "Dispatched orders "
                    "cannot be cancelled."
            }, status=400)

        order.status = "CANCELLED"

        order.save(
            update_fields=["status"]
        )

        return Response({

            "detail":
                "Sales order cancelled."
        })

    @action(
        detail=True,
        methods=["post"]
    )
    def mark_in_production(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        if order.status != "CONFIRMED":

            return Response({

                "detail":
                    "Only confirmed orders "
                    "can move to production."
            }, status=400)

        order.status = (
            "IN_PRODUCTION"
        )

        order.save(
            update_fields=["status"]
        )

        return Response({

            "detail":
                "Sales order moved to "
                "production."
        })

    @action(
        detail=True,
        methods=["post"]
    )
    def mark_qc_pending(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        if order.status != (
            "IN_PRODUCTION"
        ):

            return Response({

                "detail":
                    "Only production orders "
                    "can move to QC."
            }, status=400)

        order.status = (
            "QC_PENDING"
        )

        order.save(
            update_fields=["status"]
        )

        return Response({

            "detail":
                "Sales order moved to QC."
        })

    @action(
        detail=True,
        methods=["post"]
    )
    def mark_ready_dispatch(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        if order.status != (
            "QC_PENDING"
        ):

            return Response({

                "detail":
                    "Only QC-completed orders "
                    "can be marked ready "
                    "for dispatch."
            }, status=400)

        order.status = (
            "READY_TO_DISPATCH"
        )

        order.save(
            update_fields=["status"]
        )

        return Response({

            "detail":
                "Sales order ready "
                "for dispatch."
        })

    @action(
        detail=True,
        methods=["get"],
        url_path="dispatch-preview",
    )
    def dispatch_preview(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        serializer = DispatchPreviewSerializer(
            order
        )

        return Response(
            serializer.data
        )
    @action(
        detail=True,
        methods=["get"],
        url_path="overview",
    )
    def overview(
        self,
        request,
        pk=None
    ):

        order = self.get_object()

        serializer = (
            SalesOrderOverviewSerializer(
                order
            )
        )

        return Response(
            serializer.data
        )

from core.permissions import IsEmployee
from rest_framework import status
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError as DRFValidationError
from .services import (
    evaluate_sales_order_line_reconciliation,
    approve_order_surplus_service,
    retain_order_surplus_as_stock_service,
    approve_order_line_shortage_waiver_service,
    create_shortage_recovery_job_card_service,
    close_order_line_production_service,
    reopen_order_line_production_service,
)


class SalesOrderLineViewSet(
    viewsets.ReadOnlyModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"

    queryset = (
        SalesOrderLine.objects
        .select_related(
            "sales_order",
            "sales_order__customer",
            "product",
            "approved_by",
        )
        .order_by("-id")
    )

    serializer_class = (
        SalesOrderLineSerializer
    )

    @action(detail=True, methods=["get"], url_path="reconciliation")
    def reconciliation(self, request, pk=None):
        line = self.get_object()
        evaluate_sales_order_line_reconciliation(line)
        line.refresh_from_db()

        target_qty = line.agreed_fulfilment_quantity or line.quantity
        available_actions = []
        if line.surplus_pending_decision:
            available_actions = ["APPROVE_EXCESS", "RETAIN_AS_STOCK"]
        elif line.fulfilment_status == "SHORTAGE_PENDING_APPROVAL" or (not line.has_pending_production and line.commercial_shortage_quantity > 0):
            available_actions = ["WAIVE_SHORTAGE", "CREATE_SHORTAGE_RECOVERY"]
        elif line.has_pending_production and line.cumulative_accepted_quantity < target_qty:
            available_actions = ["CLOSE_PRODUCTION"]

        data = {
            "order_line_id": line.id,
            "order_id": line.sales_order.id,
            "order_number": line.sales_order.order_number,
            "customer_name": line.sales_order.customer.name,
            "product_id": line.product.id,
            "product_name": line.product.product_name,
            "sr_number": line.sr_number,
            "ordered_quantity": line.quantity,
            "agreed_fulfilment_quantity": target_qty,
            "unit_price": str(line.unit_price),
            "agreed_excess_unit_price": str(line.agreed_excess_unit_price) if line.agreed_excess_unit_price is not None else None,
            "cumulative_accepted_quantity": line.cumulative_accepted_quantity,
            "cumulative_rejected_quantity": line.cumulative_rejected_quantity,
            "active_planned_production_quantity": line.active_planned_production_quantity,
            "has_pending_production": line.has_pending_production,
            "commercial_surplus_quantity": line.commercial_surplus_quantity,
            "unresolved_surplus_quantity": line.unresolved_surplus_quantity,
            "commercial_shortage_quantity": line.commercial_shortage_quantity,
            "outstanding_unproduced_quantity": line.outstanding_unproduced_quantity,
            "surplus_pending_decision": line.surplus_pending_decision,
            "order_packed_quantity": line.order_packed_quantity,
            "stock_surplus_packed_quantity": line.stock_surplus_packed_quantity,
            "dispatched_quantity": line.dispatched_quantity,
            "remaining_to_pack": line.remaining_to_pack,
            "fulfilment_status": line.fulfilment_status,
            "customer_approval_ref": line.customer_approval_ref,
            "customer_approval_notes": line.customer_approval_notes,
            "approved_by": line.approved_by.email if line.approved_by else None,
            "approved_at": line.approved_at,
            "approval_reason": line.approval_reason,
            "available_actions": available_actions,
        }
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="resolve-surplus")
    def resolve_surplus(self, request, pk=None):
        line = self.get_object()
        decision = request.data.get("decision")

        if not decision:
            return Response(
                {"detail": "decision is required ('APPROVE_EXCESS' or 'RETAIN_AS_STOCK')."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            if decision == "APPROVE_EXCESS":
                ref = request.data.get("customer_approval_ref")
                notes = request.data.get("customer_approval_notes", "")
                approved_qty = request.data.get("approved_excess_quantity")
                agreed_price = request.data.get("agreed_excess_unit_price")
                reason = request.data.get("approval_reason", request.data.get("reason", ""))

                updated_line = approve_order_surplus_service(
                    sales_order_line_id=line.id,
                    customer_approval_ref=ref,
                    user=request.user,
                    customer_approval_notes=notes,
                    approved_excess_quantity=int(approved_qty) if approved_qty is not None else None,
                    agreed_excess_unit_price=agreed_price,
                    approval_reason=reason,
                )
                return Response(
                    {
                        "detail": "Commercial excess approved and allocated to sales order.",
                        "order_line": SalesOrderLineSerializer(updated_line).data,
                    },
                    status=status.HTTP_200_OK,
                )

            elif decision == "RETAIN_AS_STOCK":
                reason = request.data.get("approval_reason", request.data.get("reason", ""))
                ref = request.data.get("customer_approval_ref", "")
                notes = request.data.get("customer_approval_notes", request.data.get("notes", ""))
                upp = request.data.get("units_per_packet")

                updated_line, packets_created = retain_order_surplus_as_stock_service(
                    sales_order_line_id=line.id,
                    user=request.user,
                    approval_reason=reason,
                    customer_approval_ref=ref,
                    customer_approval_notes=notes,
                    units_per_packet=int(upp) if upp is not None else None,
                )
                return Response(
                    {
                        "detail": f"Commercial surplus retained as finished stock ({len(packets_created)} packets created).",
                        "packets_created_count": len(packets_created),
                        "packet_ids": [p.id for p in packets_created],
                        "order_line": SalesOrderLineSerializer(updated_line).data,
                    },
                    status=status.HTTP_200_OK,
                )

            else:
                return Response(
                    {"detail": f"Unsupported decision '{decision}'. Must be 'APPROVE_EXCESS' or 'RETAIN_AS_STOCK'."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except (DjangoValidationError, DRFValidationError) as e:
            detail = e.messages if hasattr(e, "messages") else str(e)
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="resolve-shortage")
    def resolve_shortage(self, request, pk=None):
        line = self.get_object()
        decision = request.data.get("decision")

        if not decision:
            return Response(
                {"detail": "decision is required ('WAIVE_SHORTAGE', 'CREATE_SHORTAGE_RECOVERY', or 'CLOSE_PRODUCTION')."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            if decision in ["WAIVE_SHORTAGE", "APPROVE_PARTIAL"]:
                ref = request.data.get("customer_approval_ref", request.data.get("shortage_waiver_customer_ref", ""))
                notes = request.data.get("notes", request.data.get("shortage_waiver_notes", request.data.get("reason", "")))
                waived_qty = request.data.get("waived_quantity")

                updated_line = approve_order_line_shortage_waiver_service(
                    sales_order_line_id=line.id,
                    user=request.user,
                    waived_quantity=int(waived_qty) if waived_qty is not None else None,
                    reason=notes,
                    notes=notes,
                    customer_approval_ref=ref,
                )
                return Response(
                    {
                        "detail": f"Commercial shortage waiver approved ({updated_line.waived_quantity} units waived).",
                        "order_line": SalesOrderLineSerializer(updated_line).data,
                    },
                    status=status.HTTP_200_OK,
                )

            elif decision == "CREATE_SHORTAGE_RECOVERY":
                planned_qty = request.data.get("planned_quantity")
                parent_jc_id = request.data.get("parent_job_card_id")
                remarks = request.data.get("remarks", "")

                job_card = create_shortage_recovery_job_card_service(
                    sales_order_line_id=line.id,
                    user=request.user,
                    planned_quantity=int(planned_qty) if planned_qty is not None else None,
                    parent_job_card_id=parent_jc_id,
                    remarks=remarks,
                )
                line.refresh_from_db()
                return Response(
                    {
                        "detail": f"Shortage recovery Job Card {job_card.job_card_number} created successfully.",
                        "job_card_id": job_card.id,
                        "job_card_number": job_card.job_card_number,
                        "planned_quantity": job_card.planned_quantity,
                        "order_line": SalesOrderLineSerializer(line).data,
                    },
                    status=status.HTTP_201_CREATED,
                )

            elif decision == "CLOSE_PRODUCTION":
                reason = request.data.get("reason", "")
                updated_line = close_order_line_production_service(
                    sales_order_line_id=line.id,
                    user=request.user,
                    reason=reason,
                )
                return Response(
                    {
                        "detail": "Production explicitly closed for this sales order line.",
                        "order_line": SalesOrderLineSerializer(updated_line).data,
                    },
                    status=status.HTTP_200_OK,
                )

            elif decision == "REOPEN_PRODUCTION":
                reason = request.data.get("reason", "")
                updated_line = reopen_order_line_production_service(
                    sales_order_line_id=line.id,
                    user=request.user,
                    reason=reason,
                )
                return Response(
                    {
                        "detail": "Production reopened successfully for this sales order line.",
                        "order_line": SalesOrderLineSerializer(updated_line).data,
                    },
                    status=status.HTTP_200_OK,
                )

            else:
                return Response(
                    {
                        "detail": f"Unsupported decision '{decision}'. "
                        "Must be 'WAIVE_SHORTAGE', 'CREATE_SHORTAGE_RECOVERY', or 'CLOSE_PRODUCTION'."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except (DjangoValidationError, DRFValidationError) as e:
            detail = e.messages if hasattr(e, "messages") else str(e)
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)

from django.db.models import F

class PendingSalesOrderLineViewSet(
    viewsets.ReadOnlyModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"

    serializer_class = (
        SalesOrderLineSerializer
    )

    queryset = (

    SalesOrderLine.objects

    .select_related(
        "sales_order",
        "sales_order__customer",
        "product",
    )

    .annotate(

        active_production_request=Exists(

            ProductionRequest.objects.filter(

                sales_order_line=OuterRef("pk")

            ).exclude(

                status="CANCELLED"

            )

        )

    )

    .filter(

        sales_order__status="CONFIRMED",

        quantity__gt=F(

            "fulfilled_quantity"

        ),

        active_production_request=False,

    )

    .order_by(

        "sales_order__order_date"

    )

)