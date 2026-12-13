"""
GET  /api/company-profile/  any signed-in user (forms need addresses/state)
PUT/PATCH                   admin only
"""

from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import RoleAccess

from .models import CompanyProfile
from .serializers import CompanyProfileSerializer


class CompanyProfileView(APIView):

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "admin"

    def get(self, request):
        profile = CompanyProfile.current() or CompanyProfile(state="")
        return Response(CompanyProfileSerializer(profile).data)

    def _save(self, request, partial):
        profile = CompanyProfile.current()
        serializer = CompanyProfileSerializer(profile, data=request.data, partial=partial and profile is not None)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        # A new reminder window changes which invoices are "due soon".
        from invoicing.services import refresh_payment_alerts
        refresh_payment_alerts()
        return Response(serializer.data)

    def put(self, request):
        return self._save(request, partial=False)

    def patch(self, request):
        return self._save(request, partial=True)
