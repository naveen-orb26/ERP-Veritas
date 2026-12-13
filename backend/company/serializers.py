import re

from rest_framework import serializers

from .models import CompanyProfile, CompanyProfileChange

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z0-9]{13}$")


class CompanyProfileSerializer(serializers.ModelSerializer):

    updated_by_email = serializers.EmailField(source="updated_by.email", read_only=True, default=None)

    def validate_financial_year_start_month(self, value):
        if not 1 <= value <= 12:
            raise serializers.ValidationError("Enter a month from 1 to 12.")
        return value

    class Meta:
        model = CompanyProfile
        fields = [
            "legal_name", "trade_name", "gstin", "pan_number", "state", "state_code",
            "billing_address", "shipping_address", "phone", "email",
            "payment_reminder_days", "financial_year_start_month", "updated_at", "updated_by_email",
        ]
        read_only_fields = ["updated_at", "updated_by_email"]

    def validate_state(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("State is required: it decides the GST split.")
        return value

    def validate_gstin(self, value):
        value = (value or "").strip().upper()
        if value and not GSTIN_RE.match(value):
            raise serializers.ValidationError("GSTIN must be 15 characters: 2-digit state code then 13 letters/digits.")
        return value

    def validate(self, attrs):
        gstin = attrs.get("gstin", getattr(self.instance, "gstin", ""))
        code = attrs.get("state_code", getattr(self.instance, "state_code", ""))
        if gstin and code and gstin[:2] != code:
            raise serializers.ValidationError({"state_code": "Must match the first two digits of the GSTIN."})
        return attrs


class CompanyProfileChangeSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    proposed_by_email = serializers.EmailField(source="proposed_by.email", read_only=True)
    decided_by_email = serializers.EmailField(source="decided_by.email", read_only=True, default=None)
    needs_role = serializers.SerializerMethodField()

    class Meta:
        model = CompanyProfileChange
        fields = [
            "id", "status", "status_display", "changes", "previous", "reason",
            "proposed_by", "proposed_by_email", "proposed_by_role", "proposed_at",
            "decided_by", "decided_by_email", "decided_at", "decision_note", "needs_role",
        ]
        read_only_fields = fields

    def get_needs_role(self, obj):
        """Role that must approve or reject a pending change."""
        if obj.status != CompanyProfileChange.STATUS_PENDING:
            return None
        return "admin" if obj.proposed_by_role == "board" else "board"
