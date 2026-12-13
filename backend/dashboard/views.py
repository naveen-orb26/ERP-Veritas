from rest_framework.response import Response
from rest_framework.views import APIView

from activity_log.models import ActivityLog
from core.permissions import RoleAccess

from .analytics import RANGES, build_analytics, snapshot


class DashboardOverviewAPIView(APIView):
    """Current state only (no period): backlog, stock, production, receivables,
    alerts, plus the latest activity. Board and admin (D5)."""

    permission_classes = [RoleAccess]
    read_role = "board"
    write_role = "board"

    def get(self, request):
        activity = [
            {
                "module": entry.module,
                "action": entry.action,
                "description": entry.description,
                "timestamp": entry.timestamp,
                "reference_id": entry.reference_id,
            }
            for entry in ActivityLog.objects.select_related("user").order_by("-timestamp")[:8]
        ]
        return Response({"snapshot": snapshot(), "activity": activity})


class DashboardAnalyticsAPIView(APIView):
    """GET /api/dashboard/analytics/?range=30d|90d|12m|fy (board and admin)."""

    permission_classes = [RoleAccess]
    read_role = "board"
    write_role = "board"

    def get(self, request):
        range_key = request.query_params.get("range", "30d")
        if range_key not in RANGES:
            return Response({"detail": f"range must be one of {', '.join(RANGES)}."}, status=400)
        return Response(build_analytics(range_key))
