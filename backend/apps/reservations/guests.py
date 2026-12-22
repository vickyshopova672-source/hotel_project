"""The register of guests. ``save_guest`` validates an instance with its new values already set."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.encryption import blind_index
from apps.core.exceptions import ConflictError
from apps.core.services import restore, save_record, soft_delete
from apps.nomenclatures.models import Country, require_listed
from apps.organizations.validators import compact

from .models import HOSTED, OPEN, Guest, ReservedRoom, Sex, Status
from .personal_numbers import egn_birth_date, egn_is_male, is_valid_egn, is_valid_lnch

MAX_FOUND = 10
DOCUMENT_FIELDS = ("document_type", "document_number", "document_issued_on", "document_country")


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------
def _check_personal_number(guest: Guest) -> None:
    number = guest.personal_number
    if not number:
        return
    if is_valid_egn(number) and (guest.citizenship == "BG" or not is_valid_lnch(number)):
        if egn_birth_date(number) != guest.birth_date:
            raise ValidationError({"birth_date": _("The birth date does not match the personal number.")})
        if egn_is_male(number) != (guest.sex == Sex.MALE):
            raise ValidationError({"sex": _("The sex does not match the personal number.")})
    elif guest.citizenship == "BG" or not is_valid_lnch(number):
        raise ValidationError({"personal_number": _("The personal number is not valid.")})


def _check_document(guest: Guest) -> None:
    today = timezone.localdate()
    if guest.document_country:
        require_listed(Country, guest, "document_country")
    issued = guest.document_issued_on
    if issued and (issued > today or (guest.birth_date and issued < guest.birth_date)):
        raise ValidationError({"document_issued_on": _("The date is not possible.")})


def _check_place(guest: Guest) -> None:
    """Locks the reserved room, so that two people cannot enter one guest too many."""
    reserved = ReservedRoom.objects.select_for_update().get(pk=guest.reserved_room_id)
    is_new = guest.pk is None or guest.is_deleted
    if reserved.status not in (*OPEN, *HOSTED) or (is_new and reserved.status == Status.CHECKED_OUT):
        raise ConflictError(_("Guests cannot be entered for this room any more."), code="room_not_open")
    if not is_new:
        return
    if reserved.guests.filter(left_at=None).count() >= reserved.expected_guests:
        raise ConflictError(
            _("All guests of this room have been entered. To add one, first change the number of guests."),
            code="room_is_full",
        )
    # Entered during the stay: the person is at the reception. A restored one is expected again.
    if reserved.status == Status.CHECKED_IN and guest.pk is None:
        guest.arrived_at = timezone.now()


def _others_present(reserved: ReservedRoom, guest: Guest) -> bool:
    present = reserved.guests.filter(left_at=None, arrived_at__isnull=False)
    return present.exclude(pk=guest.pk).exists()


@transaction.atomic
def save_guest(guest: Guest) -> None:
    _check_place(guest)
    guest.personal_number = compact(guest.personal_number)
    guest.document_number = compact(guest.document_number)
    if guest.birth_date is None:
        raise ValidationError({"birth_date": _("This field is required.")})
    if guest.birth_date > timezone.localdate():
        raise ValidationError({"birth_date": _("The birth date is in the future.")})
    require_listed(Country, guest, "citizenship")
    _check_personal_number(guest)
    _check_document(guest)
    guest.personal_number_index = blind_index(guest.personal_number)
    guest.document_number_index = blind_index(guest.document_number)
    save_record(guest)


@transaction.atomic
def delete_guest(guest: Guest) -> None:
    """For a guest entered by mistake. One who has left stays in the register."""
    reserved = ReservedRoom.objects.select_for_update().get(pk=guest.reserved_room_id)
    if reserved.status == Status.CHECKED_OUT or guest.left_at:
        raise ConflictError(_("The guest has already stayed and remains in the register."), code="has_stayed")
    if reserved.status == Status.CHECKED_IN and guest.arrived_at and not _others_present(reserved, guest):
        raise ConflictError(_("This is the only guest in the room."), code="last_guest")
    soft_delete(guest)


@transaction.atomic
def restore_guest(guest: Guest) -> None:
    if not guest.first_name:
        raise ConflictError(_("The data of this guest has been erased."), code="erased")
    _check_place(guest)
    restore(guest)


@transaction.atomic
def arrive(guest: Guest) -> None:
    """Comes later than the others in the room."""
    reserved = ReservedRoom.objects.select_for_update().get(pk=guest.reserved_room_id)
    guest.refresh_from_db()
    if reserved.status != Status.CHECKED_IN:
        raise ConflictError(_("The room has not been checked in."), code="not_checked_in")
    if guest.arrived_at:
        raise ConflictError(_("The guest has already arrived."), code="has_arrived")
    guest.arrived_at = timezone.now()
    save_record(guest)


@transaction.atomic
def undo_arrive(guest: Guest) -> None:
    """Marked by mistake. Only on the same day: later the register has been reported."""
    reserved = ReservedRoom.objects.select_for_update().get(pk=guest.reserved_room_id)
    guest.refresh_from_db()
    if reserved.status != Status.CHECKED_IN or guest.left_at or not guest.arrived_at:
        raise ConflictError(_("The guest is not in the hotel."), code="not_checked_in")
    if timezone.localdate(guest.arrived_at) != timezone.localdate():
        raise ConflictError(_("This can be taken back only on the same day."), code="too_late")
    if not _others_present(reserved, guest):
        raise ConflictError(
            _("This is the only guest in the room. Take back the check-in."), code="last_guest"
        )
    guest.arrived_at = None
    save_record(guest)


@transaction.atomic
def leave(guest: Guest) -> None:
    """One of the guests leaves earlier than the others."""
    reserved = ReservedRoom.objects.select_for_update().get(pk=guest.reserved_room_id)
    if reserved.status != Status.CHECKED_IN or guest.left_at or not guest.arrived_at:
        raise ConflictError(_("The guest is not in the hotel."), code="not_checked_in")
    if not _others_present(reserved, guest):
        raise ConflictError(_("This is the only guest in the room. Check out the room."), code="last_guest")
    guest.left_at = timezone.now()
    save_record(guest)


# --------------------------------------------------------------------------
# Personal data
# --------------------------------------------------------------------------
NO_PERSONAL_DATA = {
    **dict.fromkeys(("first_name", "middle_name", "last_name", "sex"), ""),
    **dict.fromkeys(("personal_number", "personal_number_index"), ""),
    **dict.fromkeys(("document_type", "document_number", "document_number_index", "document_country"), ""),
    **dict.fromkeys(("birth_date", "document_issued_on", "client")),
}


def forget_guests(reserved: ReservedRoom) -> None:
    """People who were entered in advance but never came: we have no reason to keep their data."""
    guests = Guest.all_objects.filter(reserved_room=reserved, arrived_at=None)
    ids = list(guests.values_list("pk", flat=True))
    Guest.history.filter(id__in=ids).delete()
    guests.update(**NO_PERSONAL_DATA, citizenship="")
    for guest in guests.alive():
        soft_delete(guest)


def find_guests(queryset, query: str) -> list[Guest]:
    """People from earlier stays, by personal number, document number or name. The latest data of each."""
    index = blind_index(compact(query))
    condition = Q(personal_number_index=index) | Q(document_number_index=index)
    if not any(character.isdigit() for character in query):
        names = Q()
        for word in query.split():
            names &= Q(first_name__icontains=word) | Q(last_name__icontains=word)
        condition |= names
    found: dict[tuple, Guest] = {}
    known = queryset.filter(condition, arrived_at__isnull=False).exclude(last_name="")
    for guest in known.order_by("-arrived_at")[:100]:
        found.setdefault((guest.full_name.lower(), guest.birth_date), guest)
    return list(found.values())[:MAX_FOUND]


def reveal(guest: Guest, *, request=None) -> dict[str, str]:
    """The whole numbers. Every time is written in the log."""
    record_event(AuditEventType.GUEST_DOCUMENTS_VIEWED, target=guest, request=request)
    return {"personal_number": guest.personal_number, "document_number": guest.document_number}
