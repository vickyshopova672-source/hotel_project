"""Data for the room chart (rooms by days, with who stays where) and for the dashboard."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import (
    Case,
    DecimalField,
    Exists,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    TextChoices,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.organizations.models import Property
from apps.rooms.models import Room, RoomOutage, RoomType

from .availability import free_by_night, outages_in
from .models import DROPPED, OPEN, Charge, Payment, Reservation, ReservedRoom, Status


@dataclass
class ChartType:
    room_type: RoomType
    free: list[int]


@dataclass
class RoomChart:
    types: list[ChartType]
    rooms: list[Room]
    stays: list[ReservedRoom]
    outages: list[RoomOutage]


def _split_by_rooms(stay: ReservedRoom) -> None:
    """Sets ``room_since`` and ``earlier_rooms``: guests who were moved are shown where they were."""
    stay.room_since, stay.earlier_rooms = stay.arrival, []
    *earlier, _current = list(stay.room_stays.all()) or [None]
    for moved in earlier:
        until = timezone.localdate(moved.end)
        if until > stay.room_since:
            stay.earlier_rooms.append(
                {"room": moved.room.public_id, "date_from": stay.room_since, "date_to": until}
            )
            stay.room_since = until


def room_chart(hotel: Property, start: date, days: int) -> RoomChart:
    """``days`` nights from ``start``. Only stays that keep a room, so no cancelled or expired ones."""
    end = start + timedelta(days=days)
    stays = list(
        ReservedRoom.objects.keeping_rooms()
        .filter(reservation__property=hotel)
        # The departure day is shown too: the guests leave the room on its morning.
        .filter(arrival__lt=end, departure__gte=start)
        .select_related("reservation__client", "room_type", "room")
        .prefetch_related("room_stays__room")
        .order_by("arrival", "departure", "id")
    )
    for stay in stays:
        _split_by_rooms(stay)
    # A room that was deactivated after it had been given to guests must still be visible.
    given = {stay.room_id for stay in stays if stay.room_id}
    given |= {moved.room_id for stay in stays for moved in stay.room_stays.all()}
    rooms = list(
        Room.objects.filter(Q(is_active=True) | Q(pk__in=given), property=hotel)
        .select_related("room_type")
        .order_by("floor", "number_key")
    )
    used = {room.room_type_id for room in rooms} | {stay.room_type_id for stay in stays}
    free = free_by_night(hotel, start, end)
    types = [
        ChartType(room_type, list(free[room_type.pk].values()))
        for room_type in RoomType.objects.filter(property=hotel, pk__in=used).order_by("name", "id")
    ]
    outages = list(outages_in(start, end).filter(room__in=rooms).select_related("room"))
    return RoomChart(types, rooms, stays, outages)


# --------------------------------------------------------------------------
# The dashboard
# --------------------------------------------------------------------------
AWAITED_DAYS = 14  # what is due later does not need attention yet


class AwaitedKind(TextChoices):
    RELEASED = "released", _("Given up")
    RELEASES = "releases", _("Will be given up")
    DEPOSIT = "deposit", _("Prepayment")
    REST = "rest", _("The rest")
    ARRIVAL = "arrival", _("On arrival")
    IN_HOUSE = "in_house", _("In the hotel")
    REFUND = "refund", _("To be returned")


@dataclass
class Awaited:
    """Money that a client had to pay, or has to pay soon, or that has to be returned to them.

    Not the debts of those who have left: see the reports.
    """

    reservation: Reservation
    kind: AwaitedKind
    due: date
    amount: Decimal
    is_late: bool


def _refunds(hotels) -> QuerySet[Reservation]:
    """Finished or cancelled reservations for which more has been received than is due.

    Summed in the database: there are many old reservations, nearly all settled.
    """

    def total_of(queryset, amount):
        rows = queryset.filter(reservation=OuterRef("pk")).order_by().values("reservation")
        return Coalesce(
            Subquery(rows.annotate(sum=Sum(amount)).values("sum")), Value(0), output_field=DecimalField()
        )

    rooms = ReservedRoom.objects
    signed = Case(When(is_refund=True, then=-F("amount")), default=F("amount"), output_field=DecimalField())
    return (
        Reservation.objects.filter(property__in=hotels)
        .exclude(Exists(rooms.filter(reservation=OuterRef("pk"), status__in=(*OPEN, Status.CHECKED_IN))))
        .annotate(
            received=total_of(Payment.objects, signed),
            to_pay=total_of(rooms.exclude(status__in=DROPPED), "price")
            + total_of(Charge.objects.filter(is_cancelled=False), "amount"),
        )
        .filter(received__gt=F("to_pay"))
    )


def _awaited(reservation: Reservation, today: date) -> Awaited | None:
    if reservation.status == Status.CHECKED_IN:
        if reservation.balance <= 0:
            return None
        due = reservation.departure
        return Awaited(reservation, AwaitedKind.IN_HOUSE, due, reservation.balance, due < today)
    if reservation.status != Status.CONFIRMED:
        return None
    left = min(reservation.deposit_amount - reservation.paid, reservation.balance)
    if reservation.is_expired:
        kind, due, amount = AwaitedKind.RELEASED, reservation.hold_until, max(left, Decimal(0))
    elif reservation.arrival <= today and reservation.balance > 0:
        kind, due, amount = AwaitedKind.ARRIVAL, reservation.arrival, reservation.balance
    elif left > 0 and reservation.deposit_due and reservation.deposit_due < reservation.arrival:
        kind = AwaitedKind.RELEASES if reservation.hold_until else AwaitedKind.DEPOSIT
        due, amount = reservation.deposit_due, left
    elif reservation.rest_due and reservation.balance > 0:
        kind, due, amount = AwaitedKind.REST, reservation.rest_due, reservation.balance
    else:
        return None
    if due > today + timedelta(days=AWAITED_DAYS):
        return None
    return Awaited(reservation, kind, due, amount, due < today)


def awaited_payments(hotels) -> list[Awaited]:
    """The earliest first. A reservation that was given up is shown until the day of departure.

    Whoever pays on arrival appears on that day, and guests in the hotel until everything is paid.
    """
    today = timezone.localdate()
    until = today + timedelta(days=AWAITED_DAYS)
    rooms = ReservedRoom.objects.filter(reservation=OuterRef("pk"))
    ahead = rooms.filter(status=Status.CONFIRMED, departure__gt=today)
    has_term = Q(deposit_due__lte=until) | Q(rest_due__lte=until) | Q(hold_until__lt=today)
    found = Reservation.objects.filter(property__in=hotels).filter(
        Exists(rooms.filter(status=Status.CHECKED_IN))
        | Exists(ahead.filter(arrival__lte=today))
        | (Exists(ahead) & has_term)
    )

    def load(queryset) -> QuerySet[Reservation]:
        return queryset.select_related("client", "property").prefetch_related("rooms", "payments", "charges")

    items = [item for item in (_awaited(reservation, today) for reservation in load(found)) if item]
    items += [
        Awaited(reservation, AwaitedKind.REFUND, today, -reservation.balance, False)
        for reservation in load(_refunds(hotels))
    ]
    return sorted(items, key=lambda item: (item.due, item.reservation.number))
