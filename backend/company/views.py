"""
GET  /api/company-profile/                       any signed-in user (forms need addresses/state)
     /api/company-profile/changes/               owner (board) + admin approval of changes:
                                                 one proposes, the other role approves/rejects
GET  /api/setup-status/                          board and admin: what still has to be entered
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import RoleAccess

from . import services
from .models import CompanyProfile, CompanyProfileChange
from .serializers import CompanyProfileChangeSerializer, CompanyProfileSerializer


def _error(exc):
    detail = exc.message_dict if hasattr(exc, "message_dict") else " ".join(exc.messages)
    return Response(detail if isinstance(detail, dict) else {"detail": detail}, status=status.HTTP_400_BAD_REQUEST)


class CompanyProfileView(APIView):
    """Read the company profile. Changes go through /api/company-profile/changes/."""

    permission_classes = [RoleAccess]
    read_role = "staff"
    write_role = "board"

    def get(self, request):
        profile = CompanyProfile.current() or CompanyProfile(state="")
        return Response(CompanyProfileSerializer(profile).data)


class CompanyProfileChangeViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Proposed company profile changes. Create = propose; the other role approves or rejects."""

    permission_classes = [RoleAccess]
    read_role = "board"
    write_role = "board"
    serializer_class = CompanyProfileChangeSerializer
    queryset = CompanyProfileChange.objects.select_related("proposed_by", "decided_by")

    def create(self, request):
        """Propose a change: {field: value, ..., reason}. Needs the other role to approve."""
        data = dict(request.data)
        reason = data.pop("reason", "")
        try:
            change = services.propose_company_change(user=request.user, data=data, reason=reason)
        except DjangoValidationError as exc:
            return _error(exc)
        return Response(CompanyProfileChangeSerializer(change).data, status=status.HTTP_201_CREATED)

    def _decide(self, fn, request, pk, **kwargs):
        try:
            change = fn(int(pk), user=request.user, **kwargs)
        except CompanyProfileChange.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        except DjangoValidationError as exc:
            return _error(exc)
        return Response(CompanyProfileChangeSerializer(change).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """The other role (owner or admin) approves; the change is applied to the profile."""
        return self._decide(services.approve_company_change, request, pk, note=request.data.get("note", ""))

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """The other role rejects; the profile stays as it is."""
        return self._decide(services.reject_company_change, request, pk, note=request.data.get("note", ""))

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """The proposer withdraws a pending change."""
        return self._decide(services.cancel_company_change, request, pk)


class SetupStatusView(APIView):
    """Setup checklist for the owner and admin."""

    permission_classes = [RoleAccess]
    read_role = "board"

    def get(self, request):
        return Response(services.setup_status())
