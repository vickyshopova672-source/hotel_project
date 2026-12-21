"""What has to be submitted to ESTI, and the files with it."""

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta

from django.db import transaction
from django.db.models import F, OuterRef, Q, Subquery
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.dates import start_of
from apps.core.exceptions import ConflictError
from apps.organizations.models import Property
from apps.reservations.models import Guest
from apps.reservations.services import lock_hotel

from .file_format import guest_data, is_same, missing_fields, to_csv
from .models import EstiFile, EstiHotel, EstiRow, FileState, RowKind

# For changes that were being saved while the file was being made.
OVERLAP = timedelta(minutes=5)


@dataclass
class Change:
    """A guest who differs from what ESTI has."""

    guest: Guest
    kind: RowKind
    register_number: str
    data: dict[str, str] = field(repr=False)
    missing: list[str] = field(default_factory=list)


def _is_here(guest: Guest) -> bool:
    return guest.arrived_at is not None and not guest.is_deleted


def _candidates(settings: EstiHotel) -> list[Guest]:
    """Those never submitted and those changed since. Reading everybody would get slower every year."""
    accepted = EstiRow.objects.filter(guest=OuterRef("pk"), file__state=FileState.ACCEPTED).order_by("-id")
    guests = Guest.all_objects.filter(reserved_room__reservation__property=settings.property_id).annotate(
        last_row=Subquery(accepted.values("pk")[:1]), last_as_of=Subquery(accepted.values("file__as_of")[:1])
    )
    never = Q(last_row=None, arrived_at__gte=start_of(settings.start_on), deleted_marker=0)
    changed = Q(updated_at__gte=F("last_as_of")) | Q(reserved_room__updated_at__gte=F("last_as_of"))
    anonymized = Q(last_name="", arrived_at__isnull=False)
    found = guests.filter(never | changed).exclude(anonymized)
    return list(found.select_related("reserved_room__room", "reserved_room__reservation").order_by("id"))


def _change(guest: Guest, last: EstiRow | None, hotel: Property) -> Change | None:
    known = last is not None and last.kind != RowKind.CANCELLED
    if not _is_here(guest):
        if not known:
            return None
        # The data as ESTI has it: ours may have been erased.
        return Change(guest, RowKind.CANCELLED, last.register_number, json.loads(last.data))
    data, missing = guest_data(guest, hotel), missing_fields(guest)
    if not known:
        # A cancelled number is not used again.
        number = str(guest.public_id) if last is None else f"{guest.public_id}-{last.file_id}"
        return Change(guest, RowKind.NEW, number, data, missing)
    if is_same(data, json.loads(last.data)):
        return None
    return Change(guest, RowKind.CHANGED, last.register_number, data, missing)


def find_changes(settings: EstiHotel) -> list[Change]:
    guests = _candidates(settings)
    rows = EstiRow.objects.in_bulk([guest.last_row for guest in guests if guest.last_row])
    changes = (_change(guest, rows.get(guest.last_row), settings.property) for guest in guests)
    return [change for change in changes if change]


def waiting_file(hotel: Property) -> EstiFile | None:
    return EstiFile.objects.filter(property=hotel, state=FileState.WAITING).first()


@transaction.atomic
def create_file(settings: EstiHotel) -> EstiFile:
    lock_hotel(settings.property_id)
    if waiting_file(settings.property):
        raise ConflictError(_("First mark if ESTI accepted the previous file."), code="esti_file_waiting")
    as_of = timezone.now() - OVERLAP
    ready = [change for change in find_changes(settings) if not change.missing]
    if not ready:
        raise ConflictError(_("There is nothing to submit."), code="nothing_to_submit")
    count = Counter(change.kind for change in ready)
    file = EstiFile.objects.create(
        property=settings.property,
        unique_number=settings.unique_number,
        as_of=as_of,
        new_count=count[RowKind.NEW],
        changed_count=count[RowKind.CHANGED],
        cancelled_count=count[RowKind.CANCELLED],
    )
    EstiRow.objects.bulk_create(
        EstiRow(
            file=file,
            guest=change.guest,
            kind=change.kind,
            register_number=change.register_number,
            data=json.dumps(change.data, ensure_ascii=False),
        )
        for change in ready
    )
    return file


def file_content(file: EstiFile, *, request=None) -> bytes:
    """With whole personal numbers, so every download is written in the log."""
    rows = list(file.rows.all())
    if not rows or not all(row.data for row in rows):
        raise ConflictError(_("The personal data in this file has been erased."), code="erased")
    record_event(AuditEventType.ESTI_FILE_DOWNLOADED, target=file, data={"count": len(rows)}, request=request)
    return to_csv(
        [
            {
                "AccomodationPlaceUin": file.unique_number,
                "AccomodationRegisterUin": row.register_number,
                **json.loads(row.data),
                "RegistrationTypeCode": row.kind,
            }
            for row in rows
        ]
    )


def _answer(file: EstiFile, state: FileState) -> EstiFile:
    file = EstiFile.objects.select_for_update().get(pk=file.pk)
    if file.state != FileState.WAITING:
        raise ConflictError(_("The answer for this file is already entered."), code="wrong_status")
    file.state = state
    file.save()
    return file


@transaction.atomic
def accept(file: EstiFile) -> EstiFile:
    file = _answer(file, FileState.ACCEPTED)
    forget(list(file.rows.filter(kind=RowKind.CANCELLED).values_list("guest", flat=True)))
    return file


@transaction.atomic
def reject(file: EstiFile) -> EstiFile:
    """The same guests are submitted again with the next file."""
    file = _answer(file, FileState.REJECTED)
    file.rows.all().delete()
    return file


def forget(guest_ids: list[int]) -> None:
    """The copy of the personal data. That something was submitted remains."""
    EstiRow.objects.filter(guest__in=guest_ids).update(data="")
