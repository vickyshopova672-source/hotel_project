"""The user on whose behalf the current code runs.

Set per request by ``CurrentUserMiddleware``. Management commands, background
jobs and tests set it explicitly with ``acting_as(user)``.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_current_user: ContextVar[Any] = ContextVar("current_user", default=None)


def get_current_user() -> Any | None:
    """Return the authenticated user, or ``None`` (anonymous / system)."""
    user = _current_user.get()
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return user


@contextmanager
def acting_as(user: Any | None) -> Iterator[None]:
    token = _current_user.set(user)
    try:
        yield
    finally:
        _current_user.reset(token)
