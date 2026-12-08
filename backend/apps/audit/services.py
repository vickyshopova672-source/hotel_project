from typing import Any

from django.db import models
from django.http import HttpRequest

from apps.core.context import get_current_user
from apps.core.http import get_client_ip

from .models import AuditEvent, AuditEventType


def record_event(
    event_type: AuditEventType,
    *,
    request: HttpRequest | None = None,
    actor=None,
    actor_email: str = "",
    target: models.Model | None = None,
    success: bool = True,
    data: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an audit event. ``actor`` defaults to the current user."""
    if actor is None:
        actor = get_current_user()
    if actor is not None and not actor_email:
        actor_email = actor.email

    target_type = target_id = ""
    if target is not None:
        target_type = target._meta.label_lower
        target_id = str(getattr(target, "public_id", None) or target.pk)

    return AuditEvent.objects.create(
        event_type=event_type,
        success=success,
        actor=actor,
        actor_email=actor_email[:254],
        target_type=target_type,
        target_id=target_id,
        ip_address=get_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "") if request else "")[:500],
        data=data or {},
    )
