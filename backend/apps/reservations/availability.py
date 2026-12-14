"""Which rooms are free. The only place that decides it.

Free rooms of a type on a night = active rooms that are not out of order - reserved rooms of the type.
The result is negative if rooms went out of order after they had been sold.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta

from django.db.models import Q

from apps.organizations.models import Property
from apps.rooms.models import Room, RoomOutage

from .models import ReservedRoom


def nights(arrival: date, departure: date) -> list[date]:
    return [arrival + timedelta(days=number) for number in range((departure - arrival).days)]


def outages_in(arrival: date, departure: date):
    """Both days of an outage are included."""
    return RoomOutage.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=arrival), valid_from__lt=departure
    )


def _others(hotel: Property, arrival: date, departure: date, exclude: ReservedRoom | None):
    reserved = ReservedRoom.objects.keeping_rooms().in_period(arrival, departure)
    return reserved.filter(reservation__property=hotel).exclude(pk=exclude.pk if exclude else None)


def free_by_night(
    hotel: Property, arrival: date, departure: date, *, exclude: ReservedRoom | None = None
) -> dict[int, dict[date, int]]:
    """``{id of a room type: {night: free rooms}}``. ``exclude`` is the one being changed."""
    days = nights(arrival, departure)
    rooms = dict(Room.objects.filter(property=hotel, is_active=True).values_list("pk", "room_type_id"))
    total = Counter(rooms.values())
    taken: Counter = Counter()

    def take(type_id: int, start: date, end: date | None) -> None:
        for day in days:
            if start <= day and (end is None or day < end):
                taken[type_id, day] += 1

    for outage in outages_in(arrival, departure).filter(room__in=rooms):
        end = outage.valid_to + timedelta(days=1) if outage.valid_to else None
        take(rooms[outage.room_id], outage.valid_from, end)
    for reserved in _others(hotel, arrival, departure, exclude):
        take(reserved.room_type_id, reserved.arrival, reserved.departure)

    type_ids: Iterable[int] = hotel.room_types.values_list("pk", flat=True)
    return {type_id: {day: total[type_id] - taken[type_id, day] for day in days} for type_id in type_ids}


def free_rooms_for(reserved: ReservedRoom):
    """The rooms that can be given to ``reserved`` for its whole stay."""
    hotel = reserved.reservation.property
    period = (reserved.arrival, reserved.departure)
    taken = _others(hotel, *period, reserved).filter(room__isnull=False)
    return (
        Room.objects.filter(property=hotel, room_type=reserved.room_type_id, is_active=True)
        .exclude(pk__in=taken.values("room_id"))
        .exclude(pk__in=outages_in(*period).values("room_id"))
    )
