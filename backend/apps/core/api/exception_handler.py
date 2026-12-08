"""One error format for the whole API.

    {"error": {"code": "<machine code>", "message": "<human text>", "details": ...}}

The frontend translates by ``code``; ``message`` is a fallback.
"""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from apps.core.exceptions import DomainError

_FORWARDED_HEADERS = ("WWW-Authenticate", "Retry-After")


def _error(code: str, message: str, details=None, http_status: int = 400, headers=None) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "details": details}},
        status=http_status,
        headers=headers,
    )


def api_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        return _error(exc.code, exc.message, exc.details, exc.http_status)

    if isinstance(exc, DjangoValidationError):
        details = exc.message_dict if hasattr(exc, "error_dict") else {"non_field_errors": exc.messages}
        return _error("validation_error", "Invalid data.", details, status.HTTP_400_BAD_REQUEST)

    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # unexpected error -> Django's 500 handling and logging

    if isinstance(exc, exceptions.ValidationError):
        return _error("validation_error", "Invalid data.", response.data, response.status_code)

    detail = response.data.get("detail", "") if isinstance(response.data, dict) else response.data
    code = getattr(detail, "code", None) or getattr(exc, "default_code", "error")
    headers = {name: response[name] for name in _FORWARDED_HEADERS if response.has_header(name)}
    return _error(code, str(detail), None, response.status_code, headers=headers)
