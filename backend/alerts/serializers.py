from rest_framework import serializers

from .models import Alert, AlertEvent


class AlertEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlertEvent
        fields = ["at", "text"]


class AlertSerializer(serializers.ModelSerializer):

    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    resolved_by_email = serializers.EmailField(source="resolved_by.email", read_only=True, default=None)
    events = AlertEventSerializer(many=True, read_only=True)

    class Meta:
        model = Alert
        fields = [
            "id", "kind", "kind_label", "severity", "status", "title", "message", "link", "data",
            "opened_at", "updated_at", "resolved_at", "resolved_by_email", "resolution", "events",
        ]
        read_only_fields = fields
