"""Check-in, moving to another room and check-out."""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.exceptions import ConflictError
from apps.core.services import save_record
from apps.rooms.models import Room

from .availability import free_rooms_for, nights
from .guests import forget_guests
from .models import Guest, ReservedNight, ReservedRoom, RoomStay, Status
from .services import check_free, check_not_released, lock_hotel, price_new_nights, update_deposit


def _lock(reserved: ReservedRoom, status: str, message: str) -> ReservedRoom:
    lock_hotel(reserved.reservation.property_id)
    reserved = ReservedRoom.objects.select_for_update().get(pk=reserved.pk)
    if reserved.status != status:
        raise ConflictError(message, code="wrong_status")
    return reserved


def _check_empty(reserved: ReservedRoom) -> None:
    """The previous guests may have stayed longer than planned."""
    others = ReservedRoom.objects.filter(room=reserved.room_id, status=Status.CHECKED_IN)
    if others.exclude(pk=reserved.pk).exists():
        raise ConflictError(
            _("The previous guests of room %(number)s have not been checked out.")
            % {"number": reserved.room.number},
            code="room_occupied",
        )


def _arriving(reserved: ReservedRoom, chosen: list[Guest] | None) -> list[Guest]:
    """Who has come now. The others are expected and arrive one by one, see ``guests.arrive``."""
    entered = list(reserved.guests.all())
    if len(entered) > reserved.expected_guests:
        raise ConflictError(
            _("More guests have been entered than the reservation is for. Change the number of guests."),
            code="too_many_guests",
        )
    if chosen is None:
        chosen = entered
    if any(guest.reserved_room_id != reserved.pk for guest in chosen):
        raise ValidationError({"guests": _("The guest is in another room.")})
    if not chosen:
        raise ConflictError(_("Enter at least one guest who has arrived."), code="no_guests")
    return chosen


def _start_today(reserved: ReservedRoom) -> list[ReservedNight]:
    """Moves the arrival to today, without saving. Returns the added nights.

    Guests who come earlier pay the new nights by the price list. For those who come later the missed
    nights are not paid. The other nights keep their price.
    """
    today, before = timezone.localdate(), reserved.arrival
    if today < before:
        added = price_new_nights(reserved, nights(today, before))
        change = sum((night.amount for night in added), Decimal(0))
    else:
        added = []
        change = -sum((night.amount for night in reserved.nights.all() if night.day < today), Decimal(0))
    reserved.arrival = today
    reserved.price += change
    if reserved.manual_price is not None:
        reserved.manual_price = reserved.price
    return added


def arrival_today(reserved: ReservedRoom) -> dict:
    """What ``check_in(from_today=True)`` would do. Changes only the instance in memory."""
    old_price, result = reserved.price, {"nights": 0, "problem": "", "free_rooms": []}
    try:
        if reserved.departure <= timezone.localdate():
            raise ValidationError(_("The dates of the stay have passed."))
        result["nights"] = (reserved.arrival - timezone.localdate()).days
        _start_today(reserved)
        reserved.room = None  # another one may be given
        check_free(reserved)
        rooms = free_rooms_for(reserved).select_related("room_type").prefetch_related("amenities")
        result["free_rooms"] = rooms.order_by("floor", "number_key")
        if not result["free_rooms"]:
            raise ValidationError(_("No room is free for the whole stay."))
    except ValidationError as error:
        result["problem"] = " ".join(error.messages)
    return {**result, "price": reserved.price, "amount": reserved.price - old_price}


@transaction.atomic
def check_in(
    reserved: ReservedRoom,
    *,
    guests: list[Guest] | None = None,
    from_today: bool = False,
    room: Room | None = None,
) -> None:
    """``guests`` are those who have come; without it, all that are entered.

    ``from_today`` changes the day of arrival to today. Without it nobody can come earlier, and those
    who come later pay the missed nights too.
    """
    reserved = _lock(reserved, Status.CONFIRMED, _("Only a confirmed reservation can be checked in."))
    check_not_released(reserved)
    today, now = timezone.localdate(), timezone.now()
    if reserved.departure <= today:
        raise ConflictError(_("The dates of the stay have passed."), code="stay_is_over")
    if reserved.arrival > today and not from_today:
        raise ConflictError(_("The arrival is on another date."), code="arrival_in_future")
    if room is not None:
        reserved.room = room
    if reserved.room_id is None:
        raise ConflictError(_("Choose the room first."), code="no_room")
    arriving = _arriving(reserved, guests)
    if from_today and reserved.arrival != today:
        added = _start_today(reserved)
        reserved.nights.filter(day__lt=today).delete()
        for night in added:
            night.reserved_room = reserved
            night.save()
    check_free(reserved)
    _check_empty(reserved)
    reserved.status = Status.CHECKED_IN
    reserved.checked_in_at = now
    save_record(reserved)
    RoomStay.objects.create(reserved_room=reserved, room=reserved.room, start=now)
    for guest in arriving:
        guest.arrived_at = now
        save_record(guest)
    update_deposit(reserved.reservation)


@transaction.atomic
def move(reserved: ReservedRoom, room: Room) -> None:
    """To another room, also of another type. The agreed price does not change."""
    reserved = _lock(reserved, Status.CHECKED_IN, _("The guests are not in the hotel."))
    if room.pk == reserved.room_id:
        raise ValidationError({"room": _("The guests are already in this room.")})
    if room.property_id != reserved.reservation.property_id:
        raise ValidationError({"room": _("The room is in another hotel.")})
    reserved.room, reserved.room_type = room, room.room_type
    check_free(reserved)
    _check_empty(reserved)
    now = timezone.now()
    save_record(reserved)
    reserved.room_stays.filter(end=None).update(end=now)
    RoomStay.objects.create(reserved_room=reserved, room=room, start=now)


def _shorten(reserved: ReservedRoom, *, charge_unused: bool) -> None:
    """The guests leave earlier: the rest of the nights can be sold again."""
    end = max(timezone.localdate(), reserved.arrival + timedelta(days=1))
    if end >= reserved.departure:
        return
    unused = reserved.nights.filter(day__gte=end)
    amount = sum((night.amount for night in unused), Decimal(0))
    unused.delete()
    if charge_unused:
        last = reserved.nights.get(day=end - timedelta(days=1))
        last.amount += amount
        last.save()
    else:
        reserved.price -= amount
        if reserved.manual_price is not None:
            reserved.manual_price = reserved.price
    reserved.departure = end


@transaction.atomic
def check_out(reserved: ReservedRoom, *, charge_unused: bool = False) -> None:
    reserved = _lock(reserved, Status.CHECKED_IN, _("The guests are not in the hotel."))
    now = timezone.now()
    _shorten(reserved, charge_unused=charge_unused)
    reserved.status = Status.CHECKED_OUT
    reserved.checked_out_at = now
    save_record(reserved)
    reserved.room_stays.filter(end=None).update(end=now)
    forget_guests(reserved)  # those who never came
    for guest in reserved.guests.filter(left_at=None):
        guest.left_at = now
        save_record(guest)


# --------------------------------------------------------------------------
# Mistakes. Only on the same day: later the register has been reported.
# --------------------------------------------------------------------------
def _check_today(moment) -> None:
    if timezone.localdate(moment) != timezone.localdate():
        raise ConflictError(_("This can be taken back only on the same day."), code="too_late")


@transaction.atomic
def undo_check_in(reserved: ReservedRoom) -> None:
    reserved = _lock(reserved, Status.CHECKED_IN, _("The guests are not in the hotel."))
    _check_today(reserved.checked_in_at)
    if reserved.guests.filter(left_at__isnull=False).exists():
        raise ConflictError(_("Some of the guests have already left."), code="has_stayed")
    reserved.status = Status.CONFIRMED
    reserved.checked_in_at = None
    save_record(reserved)
    reserved.room_stays.all().delete()
    for guest in reserved.guests.all():
        guest.arrived_at = None
        save_record(guest)
    update_deposit(reserved.reservation)


@transaction.atomic
def undo_check_out(reserved: ReservedRoom) -> None:
    """A shortened stay stays shortened; the departure can then be changed."""
    reserved = _lock(reserved, Status.CHECKED_OUT, _("The guests have not been checked out."))
    _check_today(reserved.checked_out_at)
    left_at = reserved.checked_out_at
    reserved.status = Status.CHECKED_IN
    reserved.checked_out_at = None
    check_free(reserved)
    _check_empty(reserved)
    save_record(reserved)
    reserved.room_stays.filter(end=left_at).update(end=None)
    for guest in reserved.guests.filter(left_at=left_at):
        guest.left_at = None
        save_record(guest)
