"""Reports for the work in the hotel: the day, occupancy and the tourist tax."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.core.models import ALIVE
from apps.invoicing.models import TouristTaxRate
from apps.nomenclatures.models import Country
from apps.reservations.availability import nights, outages_in
from apps.reservations.models import HOSTED, ReservedNight, ReservedRoom, Status, not_released
from apps.rooms.models import Room

from .table import (
    LinkTo,
    Query,
    Row,
    Table,
    day,
    money,
    number,
    per_unit,
    percent,
    percent_of,
    text,
    total_of,
)

ADULT_AGE = 18
# An inquiry only keeps a room: nothing is sold yet.
SOLD = (Status.CONFIRMED, *HOSTED)


def sold_nights(query: Query):
    """The nights of the period, of reservations that count."""
    return ReservedNight.objects.filter(
        not_released("reserved_room__"),
        day__range=(query.start, query.end),
        reserved_room__status__in=SOLD,
        reserved_room__deleted_marker=ALIVE,
        reserved_room__reservation__deleted_marker=ALIVE,
        reserved_room__reservation__property=query.hotel,
    ).order_by()


# --------------------------------------------------------------------------
# The day
# --------------------------------------------------------------------------
def _guests(stay: ReservedRoom) -> str:
    children = len(stay.children_ages)
    return f"{stay.adults} + {children}" if children else str(stay.adults)


def _stays_table(title: str, stays: list[ReservedRoom]) -> Table:
    language = get_language()
    columns = [
        text(_("Room")),
        text(_("Room type")),
        text(_("Client")),
        text(_("Guests")),
        day(_("Arrival")),
        day(_("Departure")),
        text(_("Meals")),
        text(_("Status")),
        number(_("Reservation")),
        text(_("Notes")),
    ]
    rows = [
        Row(
            [
                stay.room.number if stay.room else "",
                stay.room_type.name_in(language),
                stay.reservation.client.display_name,
                _guests(stay),
                stay.arrival,
                stay.departure,
                stay.rate_plan.meal_plan.name_in(language),
                stay.get_status_display(),
                stay.reservation.number,
                stay.reservation.notes,
            ],
            link=str(stay.reservation.public_id),
        )
        for stay in stays
    ]
    persons = sum(stay.expected_guests for stay in stays)
    total = [_("Rooms: %(count)s") % {"count": len(stays)}, "", "", str(persons), *[None] * 6]
    return Table(title, columns, rows, total=total, link_to=LinkTo.RESERVATION)


def _eaters(stay: ReservedRoom, night: date) -> tuple[int, int]:
    """Adults and children: those who have come, or by the reservation while that is not known."""
    guests = stay.guests_on(night)
    if guests is None:
        return stay.adults, len(stay.children_ages)
    minors = sum(1 for guest in guests if guest.birth_date and _age(guest.birth_date, night) < ADULT_AGE)
    children = min(minors, len(stay.children_ages))
    return len(guests) - children, children


def _age(born: date, on: date) -> int:
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def _meals_table(query: Query, stays: list[ReservedRoom]) -> Table:
    slept_here = [stay for stay in stays if stay.arrival < query.start]
    will_sleep = [stay for stay in stays if stay.departure > query.start]
    last_night = query.start - timedelta(days=1)
    rows = []
    for title, field, guests, night in (
        (_("Breakfast"), "breakfast", slept_here, last_night),
        (_("Lunch"), "lunch", slept_here, last_night),
        (_("Dinner"), "dinner", will_sleep, query.start),
    ):
        eating = [stay for stay in guests if getattr(stay.rate_plan.meal_plan, field)]
        counts = [_eaters(stay, night) for stay in eating]
        adults, children = sum(count[0] for count in counts), sum(count[1] for count in counts)
        rows.append(Row([title, adults, children, adults + children]))
    return Table(
        _("Meals included in the price"),
        [text(_("Meal")), number(_("Adults")), number(_("Children")), number(_("Total"))],
        rows,
        note=_(
            "Breakfast and lunch: for the guests of the previous night. Dinner: for those staying tonight."
        ),
    )


def daily(query: Query) -> list[Table]:
    today = query.start
    stays = list(
        ReservedRoom.objects.keeping_rooms()
        .filter(reservation__property=query.hotel, arrival__lte=today, departure__gte=today)
        .select_related("reservation__client", "room_type", "room", "rate_plan__meal_plan")
        .prefetch_related("guests")
    )
    stays.sort(key=lambda stay: (stay.room is None, stay.room.number_key if stay.room else "", stay.pk))
    return [
        _stays_table(_("Arriving"), [stay for stay in stays if stay.arrival == today]),
        _stays_table(_("Departing"), [stay for stay in stays if stay.departure == today]),
        _stays_table(_("Staying on"), [stay for stay in stays if stay.arrival < today < stay.departure]),
        _meals_table(query, [stay for stay in stays if stay.status in SOLD]),
    ]


# --------------------------------------------------------------------------
# Occupancy
# --------------------------------------------------------------------------
def _rooms_out(query: Query, rooms: dict[int, int]) -> Counter:
    """``{(room type, day): rooms out of order}``. ``rooms`` is ``{room: room type}``."""
    end = query.end + timedelta(days=1)
    out = set()
    for outage in outages_in(query.start, end).filter(room__in=rooms):
        last = min(outage.valid_to + timedelta(days=1), end) if outage.valid_to else end
        out |= {(outage.room_id, night) for night in nights(max(outage.valid_from, query.start), last)}
    return Counter((rooms[room], night) for room, night in out)


def occupancy(query: Query) -> list[Table]:
    days = nights(query.start, query.end + timedelta(days=1))
    rooms = dict(Room.objects.filter(property=query.hotel, is_active=True).values_list("pk", "room_type_id"))
    per_type = Counter(rooms.values())
    out = _rooms_out(query, rooms)
    sold: Counter = Counter()
    amounts: defaultdict = defaultdict(Decimal)
    by_type_and_day = sold_nights(query).values_list("reserved_room__room_type", "day")
    for type_id, night, count, amount in by_type_and_day.annotate(count=Count("id"), sum=Sum("amount")):
        sold[type_id, night], amounts[type_id, night] = count, amount

    def cells(title, keys: list) -> list:
        available = sum(per_type[type_id] - out[type_id, night] for type_id, night in keys)
        count = sum(sold[key] for key in keys)
        row = [title, available, count, percent_of(count, available)]
        if query.with_money:
            amount = total_of(amounts[key] for key in keys)
            row += [amount, per_unit(amount, count), per_unit(amount, available)]
        return row

    # A type without active rooms is shown if it was sold.
    used = set(per_type) | {type_id for type_id, _night in sold}
    types = [room_type for room_type in query.hotel.room_types.order_by("name", "id") if room_type.pk in used]
    columns = [number(_("Available")), number(_("Sold")), percent(_("Occupancy"))]
    note = _(
        "Available: the rooms that are active now, without those out of order. "
        "Sold: confirmed and stayed nights, without inquiries."
    )
    if query.with_money:
        columns += [
            money(_("For nights")),
            money(_("Average price per sold night")),
            money(_("Income per available room")),
        ]
        note += " " + _("The amounts are with VAT and with everything included in the rate plan.")
    language = get_language()
    return [
        Table(
            _("By room type"),
            [text(_("Room type")), *columns],
            [Row(cells(item.name_in(language), [(item.pk, night) for night in days])) for item in types],
            total=cells(_("Total"), [(item.pk, night) for item in types for night in days]),
            note=note,
        ),
        Table(
            _("By day"),
            [day(_("Night of")), *columns],
            [Row(cells(night, [(item.pk, night) for item in types])) for night in days],
        ),
    ]


# --------------------------------------------------------------------------
# Tourist tax and guests by country
# --------------------------------------------------------------------------
def tourist_tax(query: Query) -> list[Table]:
    """Only nights that have been stayed: of guests who were checked in, until today."""
    end = min(query.end, timezone.localdate())
    stays = (
        ReservedRoom.objects.filter(
            reservation__property=query.hotel, reservation__deleted_marker=ALIVE, status__in=HOSTED
        )
        .in_period(query.start, query.end + timedelta(days=1))
        .prefetch_related("nights", "guests")
    )
    rates = list(TouristTaxRate.objects.filter(property=query.hotel).order_by("-valid_from"))
    persons: Counter = Counter()  # person-nights by amount of the tax
    without_rate = agreed = 0
    registered: Counter = Counter()  # person-nights by citizenship
    guests: Counter = Counter()
    for stay in stays:
        days = [night.day for night in stay.nights.all() if query.start <= night.day <= end]
        agreed += stay.expected_guests * len(days)
        for night in days:
            rate = next((rate for rate in rates if rate.valid_from <= night), None)
            if rate:
                persons[rate.amount] += stay.persons_on(night)
            else:
                without_rate += stay.persons_on(night)
        for guest in stay.guests.all():
            slept = sum(guest.slept_on(night) for night in days)
            if slept:
                guests[guest.citizenship] += 1
                registered[guest.citizenship] += slept

    tax_rows = [Row([amount, count, amount * count]) for amount, count in sorted(persons.items())]
    tax_note = _(
        "By the guests who have come, as in the invoices. For tonight: by the reservations, more may come."
    )
    if without_rate:
        tax_rows.append(Row([None, without_rate, None]))
        tax_note += " " + _("There is no tax rate for some of the nights: enter it in the hotel.")

    country_note = _("From the register of guests.")
    if registered.total() != agreed:
        country_note += " " + _(
            "The register has %(registered)s person-nights and the reservations have %(expected)s. "
            "Check whether all guests are entered."
        ) % {"registered": registered.total(), "expected": agreed}
    names = {
        country.code: country.name_in(get_language())
        for country in Country.all_objects.filter(code__in=list(guests))
    }
    columns = [text(_("Citizenship")), number(_("Guests")), number(_("Person-nights"))]
    foreigners = (guests.total() - guests["BG"], registered.total() - registered["BG"])
    return [
        Table(
            _("Tourist tax"),
            [money(_("Per person and night")), number(_("Person-nights")), money(_("Tax"))],
            tax_rows,
            total=[
                None,
                persons.total() + without_rate,
                total_of(amount * count for amount, count in persons.items()),
            ],
            note=tax_note,
        ),
        Table(
            _("Bulgarians and foreigners"),
            columns,
            [Row([_("Bulgarians"), guests["BG"], registered["BG"]]), Row([_("Foreigners"), *foreigners])],
            total=[_("Total"), guests.total(), registered.total()],
            note=country_note,
        ),
        Table(
            _("By country"),
            columns,
            [Row([names.get(code, code), guests[code], count]) for code, count in registered.most_common()],
        ),
    ]
