"""Business rules for rooms. ``save_*`` validate an instance with its new values already set."""

from collections.abc import Iterable
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from apps.core.services import ensure_unique, restore, save_record
from apps.nomenclatures.models import Amenity
from apps.organizations.models import Property

from .models import Room, RoomOutage, RoomType


# --------------------------------------------------------------------------
# Types
# --------------------------------------------------------------------------
def save_room_type(room_type: RoomType) -> None:
    if room_type.standard_occupancy > room_type.max_occupancy:
        raise ValidationError({"standard_occupancy": _("Must not exceed the most guests.")})
    if room_type.max_adults > room_type.max_occupancy:
        raise ValidationError({"max_adults": _("Must not exceed the most guests.")})
    if room_type.max_occupancy > room_type.max_adults + room_type.max_children:
        raise ValidationError({"max_occupancy": _("Must not exceed the adults and children together.")})
    for field in ("name", "code"):
        value = getattr(room_type, field)
        ensure_unique(RoomType, field, value, exclude_pk=room_type.pk, property=room_type.property_id)
    save_record(room_type)


# --------------------------------------------------------------------------
# Rooms
# --------------------------------------------------------------------------
def _check_same_hotel(room: Room) -> None:
    if room.room_type.property_id != room.property_id:
        raise ValidationError({"room_type": _("The room type belongs to another hotel.")})
    if room.building_id and room.building.property_id != room.property_id:
        raise ValidationError({"building": _("The building belongs to another hotel.")})


def save_room(room: Room) -> None:
    _check_same_hotel(room)
    ensure_unique(Room, "number", room.number, exclude_pk=room.pk, property=room.property_id)
    save_record(room)


@dataclass
class RowError:
    index: int
    message: str


def check_new_rooms(hotel: Property, rooms: list[Room]) -> list[RowError]:
    """What prevents each of ``rooms`` (not saved yet) from being created."""
    existing = {
        number.lower() for number in Room.objects.filter(property=hotel).values_list("number", flat=True)
    }
    seen: set[str] = set()
    errors = []
    for index, room in enumerate(rooms):
        number = room.number.lower()
        if number in existing:
            errors.append(RowError(index, _("There is already a room with this number.")))
        elif number in seen:
            errors.append(RowError(index, _("The number is repeated in the list.")))
        else:
            try:
                _check_same_hotel(room)
            except ValidationError as error:
                errors.append(RowError(index, " ".join(error.messages)))
        seen.add(number)
    return errors


@transaction.atomic
def bulk_create_rooms(hotel: Property, rooms: list[Room]) -> list[RowError]:
    """All or nothing: with any error no room is created."""
    Property.objects.select_for_update().get(pk=hotel.pk)
    errors = check_new_rooms(hotel, rooms)
    if not errors:
        for room in rooms:
            save_record(room)
    return errors


@transaction.atomic
def bulk_update_rooms(
    rooms: Iterable[Room],
    *,
    changes: dict,
    add_amenities: Iterable[Amenity] = (),
    remove_amenities: Iterable[Amenity] = (),
) -> int:
    """The same change for many rooms; all or nothing. Returns how many rooms were given."""
    locked = list(Room.objects.select_for_update().filter(pk__in=[room.pk for room in rooms]).order_by("pk"))
    for room in locked:
        if changes:
            for field, value in changes.items():
                setattr(room, field, value)
            _check_same_hotel(room)
            save_record(room)
        if remove_amenities:
            room.amenities.remove(*remove_amenities)
        if add_amenities:
            room.amenities.add(*add_amenities)
    return len(locked)


# --------------------------------------------------------------------------
# Out of order
# --------------------------------------------------------------------------
def _check_outage_overlap(outage: RoomOutage) -> None:
    # The room is locked, so that two simultaneous requests cannot both pass.
    Room.all_objects.select_for_update().get(pk=outage.room_id)
    clash = RoomOutage.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=outage.valid_from), room=outage.room_id
    ).exclude(pk=outage.pk)
    if outage.valid_to:
        clash = clash.filter(valid_from__lte=outage.valid_to)
    if clash.exists():
        raise ValidationError({"valid_from": _("The room is already out of order in this period.")})


@transaction.atomic
def save_outage(outage: RoomOutage) -> None:
    if outage.valid_to and outage.valid_to < outage.valid_from:
        raise ValidationError({"valid_to": _("The end date is before the start date.")})
    _check_outage_overlap(outage)
    save_record(outage)


@transaction.atomic
def restore_outage(outage: RoomOutage) -> None:
    _check_outage_overlap(outage)
    restore(outage)
