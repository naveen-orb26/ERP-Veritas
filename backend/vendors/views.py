from core.permissions import RoleAccess
from django.shortcuts import render
from rest_framework import viewsets

from .models import (
    Vendor,
)

from .serializers import (
    VendorSerializer,
)


# =====================================================
# VENDOR VIEWSET
# =====================================================

class VendorViewSet(

    viewsets.ModelViewSet
):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "manager"

    queryset = (
        Vendor.objects
        .order_by(
            "vendor_name"
        )
    )

    serializer_class = (
        VendorSerializer
    )