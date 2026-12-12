from core.permissions import RoleAccess
from rest_framework import status as http_status
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.permissions import IsEmployee

from .models import Dispatch

from .serializers import (
    DispatchSerializer,
)


class DispatchViewSet(
    viewsets.ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "staff"
    action_roles = {
        # Tally invoice drafts carry prices: manager and above.
        "generate_invoice": "manager",
    }

    queryset = (

        Dispatch.objects

        .select_related(

            "sales_order",

            "sales_order__customer",
        )

        .prefetch_related(

            "items",

            "items__sales_order_line",

            "items__sales_order_line__product",

            "items__packets",

            "items__packets__packet",

            "items__packets__packet__inspection",

            "items__packets__packet__inspection__batch",
        )

        .order_by("-id")
    )

    serializer_class = (
        DispatchSerializer
    )

    @action(detail=True, methods=["post"], url_path="generate-invoice")
    def generate_invoice(self, request, pk=None):
        from .services import generate_invoice_for_dispatch_service
        from invoicing.serializers import SalesInvoiceSerializer
        from django.core.exceptions import ValidationError

        dispatch = self.get_object()
        remarks = request.data.get("remarks", "")
        try:
            invoice = generate_invoice_for_dispatch_service(
                dispatch.id,
                remarks=remarks,
                user=request.user,
                ip_address=request.META.get("REMOTE_ADDR"),
            )
            return Response(SalesInvoiceSerializer(invoice).data, status=http_status.HTTP_201_CREATED)
        except ValidationError as e:
            return Response({"detail": str(e.message if hasattr(e, 'message') else e)}, status=http_status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"detail": str(e)}, status=http_status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="dispatch")
    def mark_dispatched(self, request, pk=None):
        from django.core.exceptions import ValidationError
        dispatch = self.get_object()
        if dispatch.status != "PREPARED":
            return Response(
                {"detail": f"Dispatch is already in '{dispatch.status}' status."},
                status=http_status.HTTP_400_BAD_REQUEST
            )
        try:
            dispatch.status = "DISPATCHED"
            dispatch.save()
            return Response(DispatchSerializer(dispatch).data, status=http_status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"detail": str(e.message if hasattr(e, 'message') else e)}, status=http_status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"detail": str(e)}, status=http_status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="confirm-delivery")
    def confirm_delivery(self, request, pk=None):
        from .services import confirm_delivery_service
        from django.core.exceptions import ValidationError

        dispatch = self.get_object()
        delivered_date = request.data.get("delivered_date")
        delivery_proof_ref = request.data.get("delivery_proof_ref", "")
        notes = request.data.get("notes", "")
        try:
            dispatch = confirm_delivery_service(
                dispatch.id,
                delivered_date=delivered_date,
                delivery_proof_ref=delivery_proof_ref,
                notes=notes
            )
            return Response(DispatchSerializer(dispatch).data, status=http_status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"detail": str(e.message if hasattr(e, 'message') else e)}, status=http_status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"detail": str(e)}, status=http_status.HTTP_400_BAD_REQUEST)