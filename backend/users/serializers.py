from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from authentication import throttle

from .models import User


class UserSerializer(serializers.ModelSerializer):
    """A user as the admin screen shows it."""

    role_display = serializers.CharField(source="get_role_display", read_only=True)
    is_locked = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "email", "full_name", "role", "role_display", "is_active",
            "last_login", "date_joined", "is_locked",
        ]
        read_only_fields = ["id", "email", "role_display", "last_login", "date_joined", "is_locked"]

    def get_is_locked(self, obj):
        """Signed-in attempts currently refused after too many failures."""
        return throttle.is_account_locked(obj.email)


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    class Meta:
        model = User
        fields = ["email", "full_name", "role", "password"]

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate(self, attrs):
        validate_password(attrs["password"], user=User(email=attrs.get("email", "")))
        return attrs


class SetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)
