"""
Notification centre API (read-only; alerts close by themselves).

GET /api/alerts/?status=OPEN|RESOLVED&kind=...   newest first, paginated
GET /api/alerts/summary/                          open counts for the bell
Staff do not see payment alerts (they carry money).
"""

from django.db.models import Count
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from core.permissions import RoleAccess, can_see_prices, has_role

from .models import Alert
from .serializers import AlertSerializer


class AlertPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


def refresh_time_based_alerts():
    """
    Payment due/overdue alerts depend on today's date, so they are re-checked
    when someone looks at alerts, at most every 10 minutes per server process
    (no scheduler needed). `manage.py refresh_alerts` does the same in full.
    """
    from django.core.cache import cache

    if cache.add("alerts:time-based-refresh", 1, timeout=600):
        from invoicing.services import refresh_payment_alerts
        try:
            refresh_payment_alerts()
        except Exception:  # never break reading alerts
            import logging
            logging.getLogger(__name__).exception("Payment alert refresh failed")


class AlertViewSet(viewsets.ReadOnlyModelViewSet):

    permission_classes = [RoleAccess]
    read_role = "staff"
    serializer_class = AlertSerializer
    pagination_class = AlertPagination

    def get_queryset(self):
        qs = Alert.objects.prefetch_related("events").select_related("resolved_by")
        if not can_see_prices(self.request.user):
            qs = qs.exclude(kind__in=Alert.FINANCIAL_KINDS)
        if not has_role(self.request.user, "board"):
            qs = qs.exclude(kind__in=Alert.BOARD_KINDS)
        params = self.request.query_params
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("kind"):
            qs = qs.filter(kind=params["kind"])
        # Open and critical first, then most recently changed.
        return qs.order_by("status", "-severity", "-updated_at", "-id")

    def list(self, request, *args, **kwargs):
        refresh_time_based_alerts()
        return super().list(request, *args, **kwargs)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        refresh_time_based_alerts()
        qs = Alert.objects.filter(status=Alert.STATUS_OPEN)
        if not can_see_prices(request.user):
            qs = qs.exclude(kind__in=Alert.FINANCIAL_KINDS)
        if not has_role(request.user, "board"):
            qs = qs.exclude(kind__in=Alert.BOARD_KINDS)
        by_kind = {row["kind"]: row["n"] for row in qs.values("kind").annotate(n=Count("id"))}
        return Response({
            "open": sum(by_kind.values()),
            "critical": qs.filter(severity="CRITICAL").count(),
            "by_kind": by_kind,
            "latest": AlertSerializer(qs.order_by("-severity", "-updated_at")[:8], many=True).data,
        })
