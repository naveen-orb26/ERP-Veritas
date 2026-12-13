from core.permissions import RoleAccess
from django.shortcuts import render

from django.core.exceptions import ValidationError as DjangoValidationError

from grn.services import approve_grn, cancel_grn
from rest_framework import viewsets

from .models import (
    GRN,
)

from .serializers import (

    GRNListSerializer,

    GRNDetailSerializer,

    GRNCreateUpdateSerializer,
)

from purchases.models import (
    PurchaseOrder,
    PurchaseOrderLine,
)

from rest_framework.decorators import (
    action
)

from rest_framework.response import (
    Response
)

from rest_framework import status


# =====================================================
# GRN VIEWSET
# =====================================================

class GRNViewSet(

    viewsets.ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "staff"
    action_roles = {
        "approve": "manager",
        "cancel": "manager",
    }

    queryset = (
        GRN.objects
        .prefetch_related(
            "lines"
        )
        .select_related(
            "vendor"
        )
        .order_by("-created_at")
    )

    def get_serializer_class(self):

        if self.action == "list":

            return GRNListSerializer

        if self.action == "retrieve":

            return GRNDetailSerializer

        return (
            GRNCreateUpdateSerializer
        )
    
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Stock inward: adds every line to the store and updates the PO."""
        try:
            grn = approve_grn(self.get_object(), request.user)
        except DjangoValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": f"GRN {grn.grn_number} approved; stock updated."})

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Draft: just cancelled. Approved: stock and PO receipts reversed."""
        try:
            grn = cancel_grn(self.get_object(), request.user)
        except DjangoValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": f"GRN {grn.grn_number} cancelled."})

    def destroy(self, request, *args, **kwargs):
        grn = self.get_object()
        if grn.status != "DRAFT":
            return Response(
                {"detail": "Only draft GRNs can be deleted; cancel an approved GRN instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)
