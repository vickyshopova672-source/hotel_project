"""Session-based authentication for the SPA (same origin, HttpOnly cookie + CSRF token).

Flow for the frontend:
1. GET  /auth/csrf/   -> sets the ``csrftoken`` cookie
2. POST /auth/login/  with header ``X-CSRFToken``
3. every later unsafe request sends ``X-CSRFToken`` too
"""

from django.contrib.auth import login, logout, update_session_auth_hash
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services
from apps.audit.models import AuditEventType
from apps.audit.services import record_event

from .serializers import (
    ChangePasswordSerializer,
    CurrentUserSerializer,
    LoginSerializer,
    SuperadminRecoverySerializer,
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
        user = services.login_user(request, data.validated_data["email"], data.validated_data["password"])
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
