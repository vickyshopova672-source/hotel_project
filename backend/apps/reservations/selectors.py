"""Data for the room chart: rooms by days, with who stays where."""

from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Q
from django.utils import timezone

from apps.organizations.models import Property
from apps.rooms.models import Room, RoomOutage, RoomType

from .availability import free_by_night, outages_in
from .models import ReservedRoom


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
