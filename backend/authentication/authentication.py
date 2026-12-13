from rest_framework_simplejwt.authentication import (
    JWTAuthentication,
)


class CookieJWTAuthentication(
    JWTAuthentication
):
    """
    Reads the JWT access token from the httpOnly `access_token` cookie.
    Never logs or prints the token. An invalid or expired token is treated
    as anonymous (the view's permission check then answers 401/403).
    """

    def authenticate(self, request):

        access_token = request.COOKIES.get(
            "access_token"
        )

        if not access_token:

            return None

        try:

            validated_token = (
                self.get_validated_token(
                    access_token
                )
            )

            user = self.get_user(
                validated_token
            )

        except Exception:

            return None

        return (user, validated_token)
