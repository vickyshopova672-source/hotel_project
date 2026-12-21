"""Clients nobody has worked with for years: their personal data is anonymized.

GDPR art. 5 (1) (e): personal data is kept no longer than it is needed.
"""

from datetime import date

from django.db.models import Q, QuerySet

from apps.core.dates import start_of
from apps.core.exceptions import ConflictError

from . import privacy
from .models import Client, ClientKind
from .services import anonymize_client


def unused_clients(since: date) -> QuerySet[Client]:
    """Persons without any reservation, stay, document, change or new consent since that day."""
    changed = Q(updated_at__gte=start_of(since)) | Q(marketing_consent_at__gte=start_of(since))
    clients = Client.all_objects.filter(kind=ClientKind.PERSON, anonymized_at=None).exclude(changed)
    for used in privacy.used_since(since):
        clients = clients.exclude(pk__in=used)
    return clients


def anonymize_unused_clients(since: date) -> tuple[int, int]:
    """How many were anonymized, and how many were left because something is unfinished."""
    done = skipped = 0
    for client in list(unused_clients(since)):
        try:
            anonymize_client(client)
            done += 1
        except ConflictError:
            skipped += 1
    return done, skipped
