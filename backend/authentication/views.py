from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login

from rest_framework import status
from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework_simplejwt.tokens import (
    RefreshToken,
)

from rest_framework_simplejwt.tokens import RefreshToken

from activity_log.middleware import client_ip
from activity_log.utils import log_activity

from . import throttle
from django.conf import settings



# =====================================================
# LOGIN
# =====================================================

class LoginView(APIView):

    permission_classes = [AllowAny]

    def post(self, request):

        email = str(request.data.get("email") or "").strip()
        password = str(request.data.get("password") or "")
        ip = client_ip(request)
        # Limits key on the connection address: X-Forwarded-For is client-set
        # and would let an attacker rotate addresses.
        peer = request.META.get("REMOTE_ADDR") or "-"

        if throttle.is_locked(email, peer):
            log_activity(
                user=None,
                action="LOGIN",
                module="Auth",
                reference_id="-",
                description=f"Sign-in refused for '{email[:100]}': too many failed attempts.",
                ip_address=ip,
            )
            return Response(
                {
                    "detail": (
                        "Too many failed sign-in attempts. "
                        f"Try again in {throttle.lockout_minutes()} minutes."
                    )
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        from users.models import User

        # Email is matched case-insensitively; the password must be the
        # account's own. authenticate() also refuses inactive accounts.
        target_user = (
            User.objects.filter(email__iexact=email).first()
            if email else None
        )

        user = None
        if target_user and password:
            user = authenticate(
                request,
                email=target_user.email,
                password=password,
            )

        if not user:
            throttle.record_failure(email, peer)
            log_activity(
                user=None,
                action="LOGIN",
                module="Auth",
                reference_id=target_user.pk if target_user else "-",
                description=f"Failed sign-in attempt for '{email[:100]}'.",
                ip_address=client_ip(request),
            )
            # Same message whether or not the account exists.
            error_msg = "Invalid email or password."

            return Response(
                {
                    "detail": error_msg
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        throttle.clear(email, peer)
        update_last_login(None, user)  # shown on the users screen
        log_activity(
            user=user,
            action="LOGIN",
            module="Auth",
            reference_id=user.pk,
            description=f"{user.email} signed in.",
            ip_address=client_ip(request),
        )

        refresh = RefreshToken.for_user(user)

        access_token = str(
            refresh.access_token
        )

        refresh_token = str(refresh)

        response = Response(
            {
                "detail":
                    "Login successful."
            },
            status=status.HTTP_200_OK,
        )

        # =================================================
        # ACCESS COOKIE
        # =================================================

        response.set_cookie(
            key="access_token",
            value=access_token,
            httponly=True,
            secure=settings.AUTH_COOKIE_SECURE,
            samesite="Lax",
        )

        # =================================================
        # REFRESH COOKIE
        # =================================================

        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=settings.AUTH_COOKIE_SECURE,
            samesite="Lax",
        )

        return response


# =====================================================
# REFRESH
# =====================================================

class RefreshView(APIView):

    permission_classes = [AllowAny]

    def post(self, request):

        try:

            refresh_token = request.COOKIES.get(
                "refresh_token"
            )

            if not refresh_token:

                return Response(
                    {
                        "detail":
                            "Refresh token missing."
                    },
                    status=status.HTTP_401_UNAUTHORIZED,
                )

            refresh = RefreshToken(
                refresh_token
            )

            access_token = str(
                refresh.access_token
            )

            response = Response(
                {
                    "detail":
                        "Token refreshed."
                },
                status=status.HTTP_200_OK,
            )

            response.set_cookie(
                key="access_token",
                value=access_token,
                httponly=True,
                secure=settings.AUTH_COOKIE_SECURE,
                samesite="Lax",
            )

            return response

        except Exception:

            return Response(
                {
                    "detail":
                        "Invalid refresh token."
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )


# =====================================================
# LOGOUT
# =====================================================

class LogoutView(APIView):

    def post(self, request):

        try:

            refresh_token = request.COOKIES.get(
                "refresh_token"
            )

            if refresh_token:

                token = RefreshToken(
                    refresh_token
                )

                token.blacklist()

            if request.user.is_authenticated:
                log_activity(
                    user=request.user,
                    action="LOGOUT",
                    module="Auth",
                    reference_id=request.user.pk,
                    description=f"{request.user.email} signed out.",
                    ip_address=client_ip(request),
                )
            response = Response(
                {
                    "detail":
                        "Logged out successfully."
                },
                status=status.HTTP_200_OK,
            )

            response.delete_cookie(
                "access_token"
            )

            response.delete_cookie(
                "refresh_token"
            )

            return response

        except Exception:

            return Response(
                {
                    "detail":
                        "Logout failed."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


# =====================================================
# CURRENT USER
# =====================================================

class MeView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        user = request.user

        return Response({

            "id":
                user.id,

            "email":
                user.email,

            "role":
                user.role,

            "is_staff":
                user.is_staff,

            "is_superuser":
                user.is_superuser,

            "is_active":
                user.is_active,

            "date_joined":
                user.date_joined,
        })
    
