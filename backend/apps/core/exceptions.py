"""Business-level errors raised by the service layer.

They carry a stable machine-readable ``code`` (used by the frontend for
translated messages) and are converted to HTTP responses in one place:
``apps.core.api.exception_handler``.
"""

from typing import Any


class DomainError(Exception):
    code = "domain_error"
    http_status = 400

    def __init__(self, message: str, *, code: str | None = None, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        self.details = details


class ConflictError(DomainError):
    """The operation clashes with existing data (e.g. a duplicate number)."""

    code = "conflict"
    http_status = 409


class ProtectedError(DomainError):
    """The record is referenced by other active records and cannot be changed this way."""

    code = "protected"
    http_status = 409


class ForbiddenError(DomainError):
    """The user has access to the module, but not to do this to this record."""

    code = "forbidden"
    http_status = 403


class HardDeleteForbidden(RuntimeError):
    """Programming error: records are never physically deleted through the ORM."""
