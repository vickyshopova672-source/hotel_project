"""The account of a reservation: what the received money covers, night by night, and the terms in words.

Payments belong to the whole reservation and are never tied to a night. They cover the nights in
order and then the services and penalties. Nothing here is stored, so the account can never differ
from the payments.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from django.db.models import TextChoices
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.pricing.policies import (
    Prepayment,
    Terms,
    cancellation_text,
    conditions,
    prepayment_text,
    rest_text,
)

from .models import DROPPED, OPEN, Charge, Reservation, ReservedRoom, Status


class LineState(TextChoices):
    PAID = "paid", _("Paid")
    PARTIAL = "partial", _("Partly paid")
    UNPAID = "unpaid", _("Not paid")


@dataclass
class Line:
    """A night in a room or, with ``charge``, a service or a penalty."""

    day: date
    amount: Decimal
    reserved_room: ReservedRoom | None = None
    charge: Charge | None = None
    paid: Decimal = Decimal(0)

    @property
    def left(self) -> Decimal:
        return self.amount - self.paid

    @property
    def state(self) -> LineState:
        if self.left <= 0:
            return LineState.PAID
        return LineState.PARTIAL if self.paid else LineState.UNPAID


@dataclass
class NextNights:
    """What has to be paid so that ``nights`` more nights are covered, the last one ``until``."""

    nights: int
    until: date
    amount: Decimal


@dataclass
class Folio:
    total: Decimal
    paid: Decimal
    balance: Decimal
    nights: list[Line]
    charges: list[Line]
    # What the reception may ask for now.
    deposit: Decimal | None = None
    next_nights: list[NextNights] = field(default_factory=list)


def _next_nights(nights: list[Line]) -> list[NextNights]:
    """A night of several rooms counts once: a group pays for all of them."""
    left: dict[date, Decimal] = {}
    for line in nights:
        if line.left > 0:
            left[line.day] = left.get(line.day, Decimal(0)) + line.left
    found, amount = [], Decimal(0)
    for count, day in enumerate(sorted(left), start=1):
        amount += left[day]
        found.append(NextNights(count, day, amount))
    return found


def folio_of(reservation: Reservation) -> Folio:
    rooms = [room for room in reservation.rooms.all() if room.status not in DROPPED]
    nights = [
        Line(night.day, night.amount, reserved_room=room) for room in rooms for night in room.nights.all()
    ]
    nights.sort(key=lambda line: (line.day, line.reserved_room.pk))
    charges = [
        Line(charge.day, charge.amount, reserved_room=charge.reserved_room, charge=charge)
        for charge in reservation.charges.all()
        if not charge.is_cancelled
    ]
    charges.sort(key=lambda line: (line.day, line.charge.pk))

    money = reservation.paid
    for line in (*nights, *charges):
        line.paid = min(line.amount, money)
        money -= line.paid

    folio = Folio(reservation.total, reservation.paid, reservation.balance, nights, charges)
    folio.next_nights = _next_nights(nights)
    deposit = min(reservation.deposit_amount - reservation.paid, reservation.balance)
    if rooms and deposit > 0:
        folio.deposit = deposit
    return folio


# --------------------------------------------------------------------------
# A cancellation or a no-show
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Settlement:
    """What happens with the received money if some rooms are dropped."""

    paid: Decimal
    penalty: Decimal
    # Rooms that stay, services and earlier penalties.
    other: Decimal

    @property
    def due(self) -> Decimal:
        return self.penalty + self.other

    @property
    def kept(self) -> Decimal:
        return min(self.paid, self.due)

    @property
    def to_return(self) -> Decimal:
        return max(self.paid - self.due, Decimal(0))

    @property
    def left_to_pay(self) -> Decimal:
        return max(self.due - self.paid, Decimal(0))


def settlement(reservation: Reservation, penalties: dict[int, Decimal]) -> Settlement:
    """``penalties`` by the id of each dropped room. Changes nothing."""
    dropped = sum(
        (
            room.price
            for room in reservation.rooms.all()
            if room.pk in penalties and room.status not in DROPPED
        ),
        Decimal(0),
    )
    return Settlement(
        paid=reservation.paid,
        penalty=sum(penalties.values(), Decimal(0)),
        other=reservation.total - dropped,
    )


# --------------------------------------------------------------------------
# In words: the same on the screens and in the e-mails
# --------------------------------------------------------------------------
def deposit_text(reservation: Reservation) -> str:
    """What the client has to pay and until when."""
    if reservation.status == Status.INQUIRY and not reservation.deposit_amount:
        return ""  # the conditions of the rooms say what will be asked for
    # It is given up only while it has a term: not after a payment, nor when it was taken back.
    deposit = Prepayment(
        reservation.deposit_amount, reservation.deposit_due, release=reservation.hold_until is not None
    )
    text = prepayment_text(deposit, reservation.arrival, paid=reservation.paid, on=timezone.localdate())
    if reservation.rest_due and reservation.balance > 0:
        return f"{text} {rest_text(reservation.rest_due)}"
    return text


def room_conditions(reserved: ReservedRoom) -> list[str]:
    """What a cancellation costs; for an inquiry also when it will have to be paid."""
    if reserved.status not in OPEN:
        return []
    terms, today = Terms.from_dict(reserved.terms), timezone.localdate()
    if reserved.status == Status.INQUIRY:
        return conditions(terms, reserved.night_amounts, arrival=reserved.arrival, booked_on=today)
    return cancellation_text(terms, reserved.night_amounts, arrival=reserved.arrival, on=today)
