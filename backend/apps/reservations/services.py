"""Business rules for reservations. ``save_*`` validate an instance with its new values already set.

Whatever takes a room first locks the hotel, so that two people cannot sell the last room together.
"""

from collections.abc import Callable
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.core.exceptions import ConflictError
from apps.core.services import check_parents_alive, restore, save_record, soft_delete
from apps.organizations.models import Property
from apps.pricing.calculator import calculate_nights, check_stay
from apps.pricing.models import CENT
from apps.pricing.policies import Prepayment, Terms
from apps.pricing.services import check_policy_choice, policy_of, terms_of

from .availability import free_by_night, free_rooms_for, nights, remaining_period
from .charges import charge_penalty, drop_penalties
from .guests import forget_guests
from .models import DROPPED, OPEN, Payment, Reservation, ReservedNight, ReservedRoom, Status


def lock_hotel(hotel_id: int) -> None:
    Property.all_objects.select_for_update().get(pk=hotel_id)


# --------------------------------------------------------------------------
# The reservation itself
# --------------------------------------------------------------------------
def _check_client(reservation: Reservation, previous: Reservation | None, field: str) -> None:
    client = getattr(reservation, field)
    if client is None or (previous and getattr(previous, f"{field}_id") == client.pk):
        return
    if client.is_anonymized or not client.is_active:
        raise ValidationError({field: _("This client is not active.")})


def _check_hold(reservation: Reservation) -> None:
    if reservation.hold_until is None:
        raise ValidationError({"hold_until": _("Enter until when the inquiry keeps the rooms.")})
    if reservation.hold_until < timezone.localdate():
        raise ValidationError({"hold_until": _("The date is in the past.")})


def _check_details(reservation: Reservation) -> None:
    previous = Reservation.objects.filter(pk=reservation.pk).first()
    _check_client(reservation, previous, "client")
    _check_client(reservation, previous, "payer")
    if reservation.payer_id == reservation.client_id:
        reservation.payer = None
    if not reservation.deposit_amount:
        reservation.deposit_due, reservation.release_unpaid = None, False
    if not reservation.deposit_manual:
        _follow_policy(reservation)


# --------------------------------------------------------------------------
# The deposit
# --------------------------------------------------------------------------
def _agreed_deposit(reservation: Reservation) -> Prepayment:
    return Prepayment(reservation.deposit_amount, reservation.deposit_due, reservation.release_unpaid)


def _expected_rooms(reservation: Reservation) -> list[ReservedRoom]:
    rooms = ReservedRoom.objects.filter(reservation=reservation).prefetch_related("nights")
    return [room for room in rooms if room.status not in DROPPED]


def usual_deposit(reservation: Reservation) -> Prepayment | None:
    """What the policies of the rooms ask for: the sum, by the earliest day. None if all are cancelled.

    It is given up as a whole, so only if every room would be.
    """
    rooms = _expected_rooms(reservation)
    if not rooms:
        return None
    parts = [
        Terms.from_dict(room.terms).prepayment(
            room.night_amounts,
            arrival=room.arrival,
            booked_on=reservation.confirmed_on or timezone.localdate(),
        )
        for room in rooms
        if room.status != Status.INQUIRY  # it is asked for with the confirmation
    ]
    return Prepayment(
        sum((part.amount for part in parts), Decimal(0)),
        min((part.due for part in parts if part.due), default=None),
        bool(parts) and all(part.release for part in parts),
    )


def _follow_policy(reservation: Reservation) -> bool:
    """True if the deposit has changed. That of a cancelled reservation stays as it was."""
    reservation.deposit_reason = ""
    usual = usual_deposit(reservation) if reservation.pk else None
    if usual is None or usual == _agreed_deposit(reservation):
        return False
    reservation.deposit_amount, reservation.deposit_due = usual.amount, usual.due
    reservation.release_unpaid = usual.release
    return True


def paid_for(reservation: Reservation) -> Decimal:
    return sum((item.signed_amount for item in Payment.objects.filter(reservation=reservation)), Decimal(0))


def _term_of(reservation: Reservation, rooms: list[ReservedRoom]) -> date | None:
    """The last day for the deposit, if the reservation is given up after it.

    Any received money stops that: a person has to decide what happens with it.
    """
    due = reservation.deposit_due
    if not reservation.release_unpaid or not reservation.deposit_amount or due is None:
        return None
    if any(room.status != Status.CONFIRMED or room.arrival <= due for room in rooms):
        return None
    return due if rooms and paid_for(reservation) <= 0 else None


def _follow_term(reservation: Reservation, *, renew: bool = False) -> bool:
    """Sets ``hold_until`` of a confirmed reservation, without saving. True if it takes its rooms again.

    One that was given up takes them again only after a payment, or with ``renew``: another term was agreed.
    """
    rooms = _expected_rooms(reservation)
    if any(room.status == Status.INQUIRY for room in rooms):
        return False  # the day was chosen by somebody
    booked_on = reservation.confirmed_on or timezone.localdate()
    rests = [
        Terms.from_dict(room.terms).rest_due(arrival=room.arrival, booked_on=booked_on) for room in rooms
    ]
    reservation.rest_due = min(filter(None, rests), default=None)
    was_expired, term = reservation.is_expired, _term_of(reservation, rooms)
    has_passed = term is not None and term < timezone.localdate()
    if was_expired and rooms and (has_passed or not (renew or paid_for(reservation) > 0)):
        return False
    # Never given up with a day that is already in the past: a room was added later, or somebody has
    # taken the reservation back.
    reservation.hold_until = None if has_passed else term
    return was_expired and bool(rooms)


def update_deposit(reservation: Reservation) -> None:
    """After a change of the rooms, their status or the payments."""
    before = (reservation.hold_until, reservation.rest_due)
    changed = not reservation.deposit_manual and _follow_policy(reservation)
    if _follow_term(reservation):
        lock_hotel(reservation.property_id)
        try:
            with transaction.atomic():
                save_record(reservation)
                check_rooms_free(reservation)
            return
        except ValidationError:
            # The money came too late and the rooms are sold. It is recorded anyway: the reservation
            # stays given up and the dashboard shows it, so that somebody decides.
            reservation.hold_until = before[0]
    if changed or before != (reservation.hold_until, reservation.rest_due):
        save_record(reservation)


def _check_other_deposit(reservation: Reservation) -> None:
    """A reason is needed only when the policies ask for something else."""
    if not reservation.deposit_manual:
        return
    usual = usual_deposit(reservation)
    if usual is None or not usual.amount or usual == _agreed_deposit(reservation):
        reservation.deposit_reason = ""
    elif not reservation.deposit_reason.strip():
        raise ValidationError({"deposit_reason": _("Enter the reason for the other deposit.")})


@transaction.atomic
def save_reservation(reservation: Reservation) -> None:
    _check_details(reservation)
    previous = Reservation.objects.get(pk=reservation.pk)
    has_inquiries = reservation.rooms.filter(status=Status.INQUIRY).exists()
    taken_again = False
    if not has_inquiries:
        lock_hotel(reservation.property_id)
        reservation.hold_until = previous.hold_until
        taken_again = _follow_term(
            reservation, renew=_agreed_deposit(previous) != _agreed_deposit(reservation)
        )
    elif reservation.hold_until != previous.hold_until:
        _check_hold(reservation)
        lock_hotel(reservation.property_id)
    _check_other_deposit(reservation)
    save_record(reservation)
    if taken_again or (has_inquiries and previous.is_expired and not reservation.is_expired):
        # The rooms were given up in the meantime and are taken again.
        check_rooms_free(reservation)


@transaction.atomic
def create_reservation(reservation: Reservation, rooms: list[ReservedRoom], *, confirmed: bool) -> None:
    if not rooms:
        raise ValidationError({"rooms": _("Add at least one room.")})
    _check_details(reservation)
    if not reservation.deposit_manual:
        reservation.deposit_amount, reservation.deposit_due = Decimal(0), None
        reservation.release_unpaid = False
    if confirmed:
        reservation.hold_until = None
        reservation.confirmed_on = timezone.localdate()
    else:
        _check_hold(reservation)
    lock_hotel(reservation.property_id)
    last = Reservation.all_objects.filter(property=reservation.property_id).aggregate(last=Max("number"))
    reservation.number = (last["last"] or 0) + 1
    save_record(reservation)
    for reserved in rooms:
        reserved.reservation = reservation
        reserved.status = Status.CONFIRMED if confirmed else Status.INQUIRY
        _save_room(reserved)
    _check_other_deposit(reservation)
    update_deposit(reservation)


# --------------------------------------------------------------------------
# Free rooms
# --------------------------------------------------------------------------
def check_free(reserved: ReservedRoom) -> None:
    hotel = reserved.reservation.property
    start, end = remaining_period(reserved)
    free = free_by_night(hotel, start, end, exclude=reserved)
    full = [day for day, count in free[reserved.room_type_id].items() if count < 1]
    if full:
        raise ValidationError(
            {
                "room_type": _("There is no free room “%(type)s” for the night of %(day)s.")
                % {
                    "type": reserved.room_type.name_in(get_language()),
                    "day": date_format(full[0], "SHORT_DATE_FORMAT"),
                }
            }
        )
    if reserved.room_id and start < end and not free_rooms_for(reserved).filter(pk=reserved.room_id).exists():
        raise ValidationError({"room": _("The room is not free for the whole stay.")})


def check_rooms_free(reservation: Reservation) -> None:
    """The hotel must be locked. Each room is checked against all others, also of this reservation."""
    for reserved in ReservedRoom.objects.keeping_rooms().filter(reservation=reservation):
        check_free(reserved)


# --------------------------------------------------------------------------
# Price
# --------------------------------------------------------------------------
def distribute(total: Decimal, weights: list[Decimal | None]) -> list[Decimal]:
    """Splits ``total`` in proportion to ``weights`` without losing a cent."""
    if None in weights or not sum(weights):
        weights = [Decimal(1)] * len(weights)
    whole, passed, given, parts = sum(weights), Decimal(0), Decimal(0), []
    for weight in weights:
        passed += weight
        until_now = (total * passed / whole).quantize(CENT, ROUND_HALF_UP)
        parts.append(until_now - given)
        given = until_now
    return parts


def price_new_nights(reserved: ReservedRoom, days: list[date]) -> list[ReservedNight]:
    """By the price list, to be added to a stay whose other nights do not change."""
    offer = calculate_nights(
        reserved.room_type,
        reserved.rate_plan,
        days,
        adults=reserved.adults,
        children_ages=reserved.children_ages,
    )
    if offer.problems:
        raise ValidationError({"rate_plan": " ".join(offer.problems)})
    return [
        ReservedNight(day=night.day, calculated=night.total, amount=night.total) for night in offer.nights
    ]


def _price_nights(reserved: ReservedRoom, previous: ReservedRoom | None) -> list[ReservedNight]:
    """Nights agreed earlier keep their price, unless the room type, the plan or the guests change.

    Nights that the guests have already spent keep it in any case.
    """

    def conditions(item: ReservedRoom):
        return (item.room_type_id, item.rate_plan_id, item.adults, sorted(item.children_ages))

    agreed: dict[date, Decimal] = {}
    if previous:
        unchanged = conditions(previous) == conditions(reserved)
        spent_before = timezone.localdate() if reserved.status == Status.CHECKED_IN else date.min
        agreed = {
            night.day: night.calculated
            for night in previous.nights.all()
            if night.calculated is not None and (unchanged or night.day < spent_before)
        }
    days = nights(reserved.arrival, reserved.departure)
    offer = calculate_nights(
        reserved.room_type,
        reserved.rate_plan,
        [day for day in days if day not in agreed],
        adults=reserved.adults,
        children_ages=reserved.children_ages,
    )
    if offer.problems and reserved.manual_price is None:
        raise ValidationError({"rate_plan": " ".join(offer.problems)})
    agreed.update({night.day: night.total for night in offer.nights})
    calculated = [agreed.get(day) for day in days]
    if reserved.manual_price is None:
        amounts = calculated
    else:
        amounts = distribute(reserved.manual_price, calculated)
    return [
        ReservedNight(day=day, calculated=price, amount=amount)
        for day, price, amount in zip(days, calculated, amounts, strict=True)
    ]


# --------------------------------------------------------------------------
# Reserved rooms
# --------------------------------------------------------------------------
def _check_choice(reserved: ReservedRoom, previous: ReservedRoom | None) -> None:
    for field, message in (
        ("room_type", _("The room type belongs to another hotel.")),
        ("rate_plan", _("The rate plan belongs to another hotel.")),
    ):
        record = getattr(reserved, field)
        if record.property_id != reserved.reservation.property_id:
            raise ValidationError({field: message})
        # An unchanged one is accepted: deactivating it must not block the existing reservations.
        unchanged = previous and getattr(previous, f"{field}_id") == record.pk
        if not unchanged and not record.is_active:
            raise ValidationError({field: _("It is not active.")})


def _check_hosted(reserved: ReservedRoom, previous: ReservedRoom) -> None:
    """After check-in only the departure, the guests and the agreed price can change."""
    for field in ("arrival", "room_type_id", "rate_plan_id", "policy_id", "room_id"):
        if getattr(reserved, field) != getattr(previous, field):
            raise ConflictError(
                _("The guests are already in. Only the departure, the guests and the price can change."),
                code="already_checked_in",
            )
    if reserved.expected_guests < reserved.guests.filter(left_at=None).count():
        raise ValidationError({"adults": _("More guests have been entered for this room.")})


def _check_manual_price(reserved: ReservedRoom) -> None:
    if reserved.manual_price is None:
        reserved.manual_price_reason = ""
    elif not reserved.manual_price_reason.strip():
        raise ValidationError({"manual_price_reason": _("Enter the reason for the agreed price.")})


def _take_terms(reserved: ReservedRoom, previous: ReservedRoom | None) -> None:
    """The policy of the plan, or another one with a reason. Terms agreed earlier do not change."""
    same_plan = previous is not None and previous.rate_plan_id == reserved.rate_plan_id
    if previous and reserved.policy_id == previous.policy_id and (same_plan or previous.policy_reason):
        if previous.policy_reason and not reserved.policy_reason.strip():
            reserved.policy_reason = previous.policy_reason
        elif not previous.policy_reason:
            reserved.policy_reason = ""
        return
    usual = policy_of(reserved.rate_plan)
    follows_plan = previous is not None and not same_plan and reserved.policy_id == previous.policy_id
    if reserved.policy is None or follows_plan or reserved.policy == usual:
        reserved.policy, reserved.policy_reason = usual, ""
    else:
        check_policy_choice(reserved.policy, reserved.reservation.property_id)
        if not reserved.policy_reason.strip():
            raise ValidationError({"policy_reason": _("Enter the reason for the other policy.")})
    reserved.terms = terms_of(reserved.policy).to_dict()


@transaction.atomic
def save_reserved_room(reserved: ReservedRoom) -> None:
    _save_room(reserved)
    update_deposit(reserved.reservation)


def _save_room(reserved: ReservedRoom) -> None:
    previous = ReservedRoom.objects.filter(pk=reserved.pk).first()
    hosted = reserved.status == Status.CHECKED_IN
    if reserved.status not in OPEN and not hosted:
        raise ConflictError(_("This reserved room cannot be changed any more."), code="room_not_open")
    if hosted:
        _check_hosted(reserved, previous)
    if previous is None and reserved.reservation.pk and reserved.reservation.is_expired:
        check_not_released(reserved)
        raise ConflictError(_("The term of the inquiry has passed."), code="inquiry_expired")
    _check_choice(reserved, previous)
    check_stay(reserved.arrival, reserved.departure)
    dates_changed = previous is None or (previous.arrival, previous.departure) != (
        reserved.arrival,
        reserved.departure,
    )
    # Guests who stay longer than planned: the nights until today can be added.
    earliest = timezone.localdate() + timedelta(days=0 if hosted else 1)
    if dates_changed and reserved.departure < earliest:
        raise ValidationError({"departure": _("The date is in the past.")})
    _check_manual_price(reserved)
    _take_terms(reserved, previous)
    if previous and previous.room_type_id != reserved.room_type_id and previous.room_id == reserved.room_id:
        reserved.room = None  # it is of the previous type
    lock_hotel(reserved.reservation.property_id)
    check_free(reserved)

    reserved.children_ages = sorted(reserved.children_ages, reverse=True)
    priced = _price_nights(reserved, previous)
    reserved.price = sum((night.amount for night in priced), Decimal(0))
    save_record(reserved)
    ReservedNight.objects.filter(reserved_room=reserved).delete()
    for night in priced:
        night.reserved_room = reserved
    ReservedNight.objects.bulk_create(priced)


def new_room_status(reservation: Reservation) -> str:
    """A room added later is an inquiry only while the reservation is one."""
    return Status.INQUIRY if reservation.status == Status.INQUIRY else Status.CONFIRMED


# --------------------------------------------------------------------------
# Status
# --------------------------------------------------------------------------
# Other modules that act when the reception confirms an inquiry.
_confirmed_listeners: list[Callable[[Reservation], None]] = []


def on_confirmed(listener: Callable[[Reservation], None]) -> None:
    _confirmed_listeners.append(listener)


@transaction.atomic
def confirm(reservation: Reservation) -> None:
    lock_hotel(reservation.property_id)
    inquiries = list(reservation.rooms.filter(status=Status.INQUIRY))
    if not inquiries:
        raise ConflictError(_("There is nothing to confirm."), code="nothing_to_confirm")
    for reserved in inquiries:
        reserved.status = Status.CONFIRMED
        save_record(reserved)
    reservation.hold_until = None
    reservation.confirmed_on = timezone.localdate()
    if not reservation.deposit_manual:
        _follow_policy(reservation)
    _follow_term(reservation)
    save_record(reservation)
    check_rooms_free(reservation)
    for listener in _confirmed_listeners:
        listener(reservation)


def check_not_released(reserved: ReservedRoom) -> None:
    if reserved.status == Status.CONFIRMED and reserved.reservation.is_expired:
        raise ConflictError(
            _("The prepayment was not paid in time and the rooms are free again. Take it back first."),
            code="reservation_released",
        )


@transaction.atomic
def take_back(reservation: Reservation) -> None:
    """A reservation that was given up takes its rooms again, if they are still free.

    It is not given up a second time, unless its term is in the future because the dates have changed.
    """
    lock_hotel(reservation.property_id)
    reservation = Reservation.objects.select_for_update().get(pk=reservation.pk)
    if not reservation.is_expired or reservation.status != Status.CONFIRMED:
        raise ConflictError(_("The rooms of this reservation are not given up."), code="not_released")
    reservation.hold_until = None
    _follow_term(reservation)
    save_record(reservation)
    check_rooms_free(reservation)


Penalties = dict[int, Decimal]  # by reserved room; a room that is not in it gets the proposed one


def _drop(
    reserved: ReservedRoom,
    status: str,
    reason: str,
    penalties: Penalties | None = None,
    penalty_reason: str = "",
) -> None:
    if reserved.status not in OPEN:
        raise ConflictError(_("This reserved room cannot be changed any more."), code="room_not_open")
    amount = (penalties or {}).get(reserved.pk)
    charge_penalty(reserved, no_show=status == Status.NO_SHOW, amount=amount, reason=penalty_reason)
    reserved.status = status
    reserved.cancellation_reason = reason
    save_record(reserved)
    forget_guests(reserved)


@transaction.atomic
def cancel_room(
    reserved: ReservedRoom, *, reason: str = "", penalty: Decimal | None = None, penalty_reason: str = ""
) -> None:
    reserved = ReservedRoom.objects.select_for_update().get(pk=reserved.pk)
    penalties = {} if penalty is None else {reserved.pk: penalty}
    _drop(reserved, Status.CANCELLED, reason, penalties, penalty_reason)
    update_deposit(reserved.reservation)


@transaction.atomic
def cancel(
    reservation: Reservation,
    *,
    reason: str = "",
    penalties: Penalties | None = None,
    penalty_reason: str = "",
) -> None:
    """Cancels every room that has not been used yet."""
    rooms = list(reservation.rooms.select_for_update().filter(status__in=OPEN))
    if not rooms:
        raise ConflictError(_("There is nothing to cancel."), code="nothing_to_cancel")
    for reserved in rooms:
        _drop(reserved, Status.CANCELLED, reason, penalties, penalty_reason)
    update_deposit(reservation)


@transaction.atomic
def mark_no_show(reserved: ReservedRoom, *, penalty: Decimal | None = None, penalty_reason: str = "") -> None:
    reserved = ReservedRoom.objects.select_for_update().get(pk=reserved.pk)
    if reserved.status != Status.CONFIRMED or reserved.arrival > timezone.localdate():
        raise ConflictError(
            _("Only a confirmed guest whose arrival date has come can be a no-show."), code="not_due_yet"
        )
    _drop(reserved, Status.NO_SHOW, "", {} if penalty is None else {reserved.pk: penalty}, penalty_reason)
    update_deposit(reserved.reservation)


@transaction.atomic
def reopen_room(reserved: ReservedRoom) -> None:
    """Takes back a cancellation or a no-show, if there still is a free room."""
    lock_hotel(reserved.reservation.property_id)
    reserved = ReservedRoom.objects.select_for_update().get(pk=reserved.pk)
    if reserved.status not in (Status.CANCELLED, Status.NO_SHOW):
        raise ConflictError(_("The reserved room is not cancelled."), code="room_not_cancelled")
    drop_penalties(reserved)
    reserved.status = Status.CONFIRMED
    reserved.cancellation_reason = ""
    check_free(reserved)
    save_record(reserved)
    update_deposit(reserved.reservation)


# --------------------------------------------------------------------------
# Deleting and restoring
# --------------------------------------------------------------------------
@transaction.atomic
def delete_reservation(reservation: Reservation) -> None:
    soft_delete(reservation)
    for reserved in reservation.rooms.all():
        forget_guests(reserved)


@transaction.atomic
def restore_reservation(reservation: Reservation) -> None:
    lock_hotel(reservation.property_id)
    restore(reservation)
    # The room types, plans and rooms were free to be deleted in the meantime.
    for reserved in reservation.rooms.all():
        check_parents_alive(reserved)
    check_rooms_free(reservation)


@transaction.atomic
def delete_room(reserved: ReservedRoom) -> None:
    if reserved.status not in OPEN and reserved.status != Status.CANCELLED:
        raise ConflictError(_("This reserved room cannot be changed any more."), code="room_not_open")
    if not reserved.reservation.rooms.exclude(pk=reserved.pk).exists():
        raise ConflictError(
            _("This is the only room. Cancel or delete the whole reservation."), code="last_room"
        )
    soft_delete(reserved)
    forget_guests(reserved)
    update_deposit(reserved.reservation)


@transaction.atomic
def restore_room(reserved: ReservedRoom) -> None:
    lock_hotel(reserved.reservation.property_id)
    restore(reserved)
    if ReservedRoom.objects.keeping_rooms().filter(pk=reserved.pk).exists():
        check_free(reserved)
    update_deposit(reserved.reservation)


# --------------------------------------------------------------------------
# Payments
# --------------------------------------------------------------------------
@transaction.atomic
def save_payment(payment: Payment) -> None:
    previous = Payment.objects.filter(pk=payment.pk).first()
    unchanged = previous and previous.method_id == payment.method_id
    if not unchanged and not payment.method.is_active:
        raise ValidationError({"method": _("This payment method is not active.")})
    if payment.paid_on > timezone.localdate():
        raise ValidationError({"paid_on": _("The date is in the future.")})
    lock_hotel(payment.reservation.property_id)
    save_record(payment)
    _after_payment(payment)


def _after_payment(payment: Payment) -> None:
    reservation = Reservation.objects.select_for_update().get(pk=payment.reservation_id)
    if paid_for(reservation) < 0:
        raise ValidationError({"amount": _("More would be returned than has been paid.")})
    update_deposit(reservation)


@transaction.atomic
def delete_payment(payment: Payment) -> None:
    lock_hotel(payment.reservation.property_id)
    soft_delete(payment)
    _after_payment(payment)


@transaction.atomic
def restore_payment(payment: Payment) -> None:
    lock_hotel(payment.reservation.property_id)
    restore(payment)
    _after_payment(payment)
