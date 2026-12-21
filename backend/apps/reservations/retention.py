"""The register of guests after the years for which it must be kept."""

from collections.abc import Callable
from datetime import date

from django.db import transaction
from django.db.models import QuerySet

from apps.audit.models import AuditEventType
from apps.audit.services import record_event

from .guests import NO_PERSONAL_DATA
from .models import Guest, Status

# Other modules that keep a copy of the data of the guests. They get the ids of the guests.
_listeners: list[Callable[[list[int]], None]] = []


def on_guests_anonymized(listener: Callable[[list[int]], None]) -> None:
    _listeners.append(listener)


def expired_guests(since: date) -> QuerySet[Guest]:
    """Guests whose stay ended before that day."""
    ended = Guest.all_objects.filter(reserved_room__departure__lt=since)
    return ended.exclude(last_name="").exclude(reserved_room__status=Status.CHECKED_IN)


@transaction.atomic
def anonymize_expired_guests(since: date) -> int:
    """The citizenship and the days of the stay remain for the reports: alone they identify nobody."""
    ids = list(expired_guests(since).values_list("pk", flat=True))
    if not ids:
        return 0
    Guest.history.filter(id__in=ids).delete()
    Guest.all_objects.filter(pk__in=ids).update(**NO_PERSONAL_DATA)
    for listener in _listeners:
        listener(ids)
    record_event(AuditEventType.GUESTS_ANONYMIZED, data={"count": len(ids), "until": since.isoformat()})
    return len(ids)
