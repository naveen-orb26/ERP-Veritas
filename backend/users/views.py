"""
User management (admin only, CLAUDE.md D6).

GET/POST        /api/users/                     list / create (initial password set by the admin)
GET/PATCH       /api/users/{id}/                full name, role, active
POST            /api/users/{id}/set-password/   new password (signs the user out everywhere)
POST            /api/users/{id}/unlock/         clear the failed sign-in lock

Users are never deleted (history refers to them): deactivate instead. An admin
cannot change their own role or deactivate themselves, and at least one active
admin always remains. Django admin access follows the role: only admins get it.
"""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from authentication import throttle
from core.permissions import RoleAccess

from .models import User
from .serializers import SetPasswordSerializer, UserCreateSerializer, UserSerializer


def _sign_out_everywhere(user):
    """Refresh tokens stop working; the short-lived access token expires on its own."""
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def _sync_django_admin(user):
    user.is_staff = user.role == "admin"
    user.is_superuser = user.role == "admin"


class UserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                  mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [RoleAccess]
    read_role = "admin"
    write_role = "admin"
    queryset = User.objects.order_by("-is_active", "email")
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_serializer_class(self):
        if self.action == "create":
            return UserCreateSerializer
        if self.action == "set_password":
            return SetPasswordSerializer
        return UserSerializer

    def create(self, request, *args, **kwargs):
        """Create a user with an initial password (share it with them; they keep it or ask for a reset)."""
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = User(email=data["email"], full_name=data.get("full_name", ""), role=data["role"])
        _sync_django_admin(user)
        user.set_password(data["password"])
        user.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        """Change full name, role or active. Guards keep at least one active admin."""
        user = self.get_object()
        serializer = UserSerializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        role = data.get("role", user.role)
        active = data.get("is_active", user.is_active)
        if user.pk == request.user.pk and (role != user.role or not active):
            return Response({"detail": "You cannot change your own role or deactivate yourself."},
                            status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            if user.role == "admin" and (role != "admin" or not active):
                others = User.objects.select_for_update().filter(role="admin", is_active=True).exclude(pk=user.pk)
                if not others.exists():
                    return Response({"detail": "At least one active admin must remain."},
                                    status=status.HTTP_400_BAD_REQUEST)
            was_active = user.is_active
            for field, value in data.items():
                setattr(user, field, value)
            _sync_django_admin(user)
            user.save()
        if was_active and not user.is_active:
            _sign_out_everywhere(user)
        return Response(UserSerializer(user).data)

    def update(self, request, *args, **kwargs):
        return self.partial_update(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="set-password")
    def set_password(self, request, pk=None):
        """Set a new password for the user and sign them out everywhere."""
        user = self.get_object()
        serializer = SetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        password = serializer.validated_data["password"]
        try:
            validate_password(password, user=user)
        except DjangoValidationError as exc:
            return Response({"password": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(password)
        user.save(update_fields=["password"])
        _sign_out_everywhere(user)
        throttle.unlock_account(user.email)
        return Response({"detail": f"Password changed for {user.email}."})

    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        """Clear the failed sign-in lock on this account."""
        user = self.get_object()
        throttle.unlock_account(user.email)
        return Response(UserSerializer(user).data)
