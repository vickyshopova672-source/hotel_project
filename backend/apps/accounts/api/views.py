"""Session-based authentication for the SPA (same origin, HttpOnly cookie + CSRF token).

Flow for the frontend:
1. GET  /auth/csrf/   -> sets the ``csrftoken`` cookie
2. POST /auth/login/  with header ``X-CSRFToken``
3. every later unsafe request sends ``X-CSRFToken`` too
"""

from django.conf import settings
from django.contrib.auth import login, logout, update_session_auth_hash
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services, two_factor
from apps.audit.models import AuditEventType
from apps.audit.services import record_event

from .serializers import (
    ChangePasswordSerializer,
    CodeSerializer,
    CurrentUserSerializer,
    LoginSerializer,
    PasswordAndCodeSerializer,
    PasswordSerializer,
    RecoveryCodesSerializer,
    SuperadminRecoverySerializer,
    TwoFactorSetupSerializer,
    TwoFactorStateSerializer,
)


def enforce_csrf(request) -> None:
    """DRF checks CSRF only for already authenticated users; login must be protected as well."""
    SessionAuthentication().enforce_csrf(request)


class CsrfView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={204: None})
    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses={200: CurrentUserSerializer})
    def post(self, request):
        enforce_csrf(request)
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = services.login_user(request, **data.validated_data)
        login(request, user)  # also rotates the session key and the CSRF token
        return Response(CurrentUserSerializer(user).data)


class LogoutView(APIView):
    allow_when_password_change_required = True

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        record_event(AuditEventType.LOGOUT, request=request, actor=request.user)
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    allow_when_password_change_required = True

    @extend_schema(responses={200: CurrentUserSerializer})
    def get(self, request):
        return Response(CurrentUserSerializer(request.user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    allow_when_password_change_required = True

    @extend_schema(request=ChangePasswordSerializer, responses={204: None})
    def post(self, request):
        data = ChangePasswordSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.change_password(request.user, request=request, **data.validated_data)
        update_session_auth_hash(request, request.user)  # keep this session, end all others
        return Response(status=status.HTTP_204_NO_CONTENT)


class TwoFactorView(APIView):
    """The two-step login of the current user."""

    allow_when_two_factor_missing = True

    def validated(self, serializer_class) -> dict:
        data = serializer_class(data=self.request.data)
        data.is_valid(raise_exception=True)
        return data.validated_data


class TwoFactorStateView(TwoFactorView):
    @extend_schema(responses={200: TwoFactorStateSerializer})
    def get(self, request):
        state = {
            "enabled": request.user.has_two_factor,
            "required": settings.TWO_FACTOR_REQUIRED,
            "recovery_codes_left": two_factor.recovery_codes_left(request.user),
        }
        return Response(TwoFactorStateSerializer(state).data)


class TwoFactorChangeView(TwoFactorView):
    # The password and the codes must not be guessed from a session that was left open.
    throttle_scope = "login"


class TwoFactorSetupView(TwoFactorChangeView):
    @extend_schema(request=PasswordSerializer, responses={200: TwoFactorSetupSerializer})
    def post(self, request):
        return Response(two_factor.start_setup(request.user, **self.validated(PasswordSerializer)))


class TwoFactorConfirmView(TwoFactorChangeView):
    @extend_schema(request=CodeSerializer, responses={200: RecoveryCodesSerializer})
    def post(self, request):
        codes = two_factor.confirm(request.user, request=request, **self.validated(CodeSerializer))
        return Response({"recovery_codes": codes})


class TwoFactorRecoveryCodesView(TwoFactorChangeView):
    @extend_schema(request=PasswordAndCodeSerializer, responses={200: RecoveryCodesSerializer})
    def post(self, request):
        """New codes; the old ones stop working."""
        codes = two_factor.renew_recovery_codes(request.user, **self.validated(PasswordAndCodeSerializer))
        return Response({"recovery_codes": codes})


class TwoFactorTurnOffView(TwoFactorChangeView):
    @extend_schema(request=PasswordAndCodeSerializer, responses={204: None})
    def post(self, request):
        two_factor.turn_off(request.user, request=request, **self.validated(PasswordAndCodeSerializer))
        return Response(status=status.HTTP_204_NO_CONTENT)


class SuperadminRecoveryView(APIView):
    """Used with a one-time code a DBA created in the database (see docs/recovery/)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "superadmin_recovery"

    @extend_schema(request=SuperadminRecoverySerializer, responses={204: None})
    def post(self, request):
        enforce_csrf(request)
        data = SuperadminRecoverySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.recover_superadmin(request, **data.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)
