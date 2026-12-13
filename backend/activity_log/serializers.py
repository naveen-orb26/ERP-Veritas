from rest_framework import serializers

from .models import ActivityLog


class ActivityLogSerializer(serializers.ModelSerializer):

    user_email = serializers.EmailField(source="user.email", read_only=True, default=None)
    user_role = serializers.CharField(source="user.role", read_only=True, default=None)
    action_label = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = ActivityLog
        fields = [
            "id",
            "timestamp",
            "action",
            "action_label",
            "module",
            "reference_id",
            "description",
            "ip_address",
            "user",
            "user_email",
            "user_role",
        ]
        read_only_fields = fields
