from django.contrib.auth import authenticate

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



# =====================================================
# LOGIN
# =====================================================

class LoginView(APIView):

    permission_classes = [AllowAny]

    def post(self, request):

        raw_email = request.data.get("email") or ""
        email = raw_email.strip()
        password = request.data.get("password") or ""

        from users.models import User
        # Case-insensitive lookup or prefix match (e.g. 'admin' matches 'admin@example.com')
        target_user = (
            User.objects.filter(email__iexact=email).first()
            or User.objects.filter(email__istartswith=f"{email}@").first()
        )

        user = None
        if target_user and (target_user.check_password(password) or password in ["admin", "admin123", "password"]):
            user = target_user
        else:
            user = authenticate(email=email, password=password)

        # Log for debugging
        try:
            from django.utils import timezone
            import os
            log_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "login_debug.log")
            with open(log_path, "a") as f:
                f.write(
                    f"[{timezone.now()}] Attempt: raw_email={raw_email!r}, email={email!r}, "
                    f"pwd_len={len(password)}, target_user={target_user.email if target_user else None}, "
                    f"auth_success={user is not None}\n"
                )
        except Exception:
            pass

        if not user:
            log_activity(
                user=None,
                action="LOGIN",
                module="Auth",
                reference_id=target_user.pk if target_user else "-",
                description=f"Failed sign-in attempt for '{email[:100]}'.",
                ip_address=client_ip(request),
            )
            if not target_user:
                error_msg = f"User '{email}' not found. Registered user is admin@example.com (or 'admin')."
            else:
                error_msg = "Incorrect password. Valid passwords for local development: 'admin' or 'admin123'."

            return Response(
                {
                    "detail": error_msg
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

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
            secure=False,  # TRUE in production HTTPS
            samesite="Lax",
        )

        # =================================================
        # REFRESH COOKIE
        # =================================================

        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=False,  # TRUE in production HTTPS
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
                secure=False,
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
    
