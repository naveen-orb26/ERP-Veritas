import re

from rest_framework import serializers

from .models import CompanyProfile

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
