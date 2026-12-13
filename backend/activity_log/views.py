"""
Activity log viewer API (P2-B): read-only, board and admin only (D5).

GET /api/activity-logs/?module=&action=&user=&reference_id=&q=&date_from=&date_to=&page=&page_size=
GET /api/activity-logs/facets/   -> modules, actions and users for filter menus
"""

from datetime import datetime, time

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from core.permissions import RoleAccess

from .models import ActivityLog
from .serializers import ActivityLogSerializer


class ActivityLogPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


def _parse_bound(value, name, end_of_day):
    """
    Accepts a full ISO timestamp with offset (what the viewer sends, so days
    follow the user's local time) or a plain YYYY-MM-DD in server time.
    """
    # A bare date first: parse_datetime would read it as midnight.
    try:
        day = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        day = None
    if day is not None:
        return timezone.make_aware(
            datetime.combine(day, time.max if end_of_day else time.min),
            timezone.get_current_timezone(),
        )
    try:
        moment = parse_datetime(value)
    except ValueError:
        moment = None
    if moment is None:
        raise ValidationError({name: "Use an ISO timestamp or YYYY-MM-DD."})
    return moment if timezone.is_aware(moment) else timezone.make_aware(moment)


class ActivityLogViewSet(viewsets.ReadOnlyModelViewSet):

    permission_classes = [RoleAccess]
    read_role = "board"
    write_role = "board"

    serializer_class = ActivityLogSerializer
    pagination_class = ActivityLogPagination

    def get_queryset(self):
        qs = ActivityLog.objects.select_related("user").order_by("-timestamp", "-id")
        params = self.request.query_params

        if params.get("module"):
            qs = qs.filter(module=params["module"])
        if params.get("action"):
            valid = {choice for choice, _ in ActivityLog.ACTION_CHOICES}
            if params["action"] not in valid:
                raise ValidationError({"action": f"Must be one of {sorted(valid)}."})
            qs = qs.filter(action=params["action"])
        if params.get("user"):
            value = params["user"]
            qs = qs.filter(user_id=value) if value.isdigit() else qs.filter(user__email__icontains=value)
        if params.get("reference_id"):
            qs = qs.filter(reference_id=params["reference_id"])
        if params.get("q"):
            qs = qs.filter(Q(description__icontains=params["q"]) | Q(reference_id=params["q"]))

        if params.get("date_from"):
            qs = qs.filter(timestamp__gte=_parse_bound(params["date_from"], "date_from", False))
        if params.get("date_to"):
            qs = qs.filter(timestamp__lte=_parse_bound(params["date_to"], "date_to", True))
        return qs

    @action(detail=False, methods=["get"])
    def facets(self, request):
        logs = ActivityLog.objects.all()
        users = (
            logs.filter(user__isnull=False)
            .values("user_id", "user__email", "user__role")
            .distinct()
            .order_by("user__email")
        )
        return Response({
            "modules": sorted(set(logs.values_list("module", flat=True))),
            "actions": [{"value": value, "label": label} for value, label in ActivityLog.ACTION_CHOICES],
            "users": [
                {"id": row["user_id"], "email": row["user__email"], "role": row["user__role"]}
                for row in users
            ],
        })
