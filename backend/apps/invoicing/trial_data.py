"""Clearing what was entered while the system was being tried out, before the real work starts.

This is the only place that deletes issued documents. It is not in the application: it can only be
run on the server, with the name of the database typed by hand.
"""

from django.db import transaction
from django.db.models import Min

from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.services import save_record
from apps.esti.models import EstiFile, EstiRow
from apps.organizations.models import InvoiceBook
from apps.parties.models import Client
from apps.reservations.models import (
    Charge,
    Guest,
    Payment,
    Reservation,
    ReservedNight,
    ReservedRoom,
    RoomStay,
)

from .models import Invoice, InvoiceLine

# A record is before those it refers to.
ACTIVITY = (
    InvoiceLine,
    Invoice,
    Charge,
    Payment,
    EstiRow,
    EstiFile,
    Guest,
    RoomStay,
    ReservedNight,
    ReservedRoom,
    Reservation,
)


def _models(keep_clients: bool) -> tuple:
    return ACTIVITY if keep_clients else (*ACTIVITY, Client)


def _everything(model):
    """With the records that are marked as deleted."""
    return getattr(model, "all_objects", model.objects).all()


def count_trial_data(*, keep_clients: bool) -> dict[str, int]:
    return {
        str(model._meta.verbose_name_plural): _everything(model).count() for model in _models(keep_clients)
    }


def _reset_books() -> None:
    """To the number before the first trial document: a book does not always start from its beginning."""
    for book in InvoiceBook.all_objects.exclude(last_issued_on=None):
        first = _everything(Invoice).filter(book=book).aggregate(first=Min("number"))["first"]
        book.next_number = first or book.start_number
        book.last_issued_on = None
        save_record(book)


@transaction.atomic
def clear_trial_data(*, keep_clients: bool) -> dict[str, int]:
    """Stays: companies, hotels, rooms, prices, lists, suppliers, users and the log of events."""
    counts = count_trial_data(keep_clients=keep_clients)
    _reset_books()
    # These refer to other records of the same kind or in the opposite direction.
    InvoiceLine.objects.update(advance_invoice=None)
    _everything(Invoice).update(corrects=None)
    for model in _models(keep_clients):
        if hasattr(model, "history"):
            model.history.all().delete()
        records = _everything(model)
        records._raw_delete(records.db)
    record_event(AuditEventType.TRIAL_DATA_CLEARED, data={"count": sum(counts.values())})
    return counts
