"""The price of a stay. The only place where prices are calculated.

For every night:

1. Children whose charge is zero are free and are left out of the calculation.
2. The regular places of the room are taken first by the adults, then by the children, oldest first.
3. If there are free regular places, the discount for that number of guests is taken off, if there is one.
4. Children on regular places get the discount of their age group, but the stay never costs less than
   for the adults alone.
5. Every guest above the regular places pays the charge of the age group. The first ones of the group are
   free, if the charge says so.

Percents are of the daily price of the room, and those for children on regular places are of the price of
one such place. Whether a room is free is not checked here.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.nomenclatures.models import AgeGroup
from apps.organizations.models import Property
from apps.rooms.models import RoomType

from .models import Adjustment, ChildDiscount, DailyRate, ExtraPersonCharge, OccupancyDiscount, RatePlan
from .policies import Terms, conditions
from .services import default_policy, terms_of

MAX_NIGHTS = 365


@dataclass
class Line:
    kind: str  # room, discount, child or extra
    amount: Decimal
    guests: int | None = None
    age_group: AgeGroup | None = None


@dataclass
class Night:
    day: date
    lines: list[Line]
    # How many guests pay for all regular places, because there is no discount for so few.
    full_price_for: int | None = None

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), Decimal(0))


@dataclass
class Offer:
    """A room type under a rate plan. With ``problems`` it cannot be sold and has no total."""

    room_type: RoomType
    rate_plan: RatePlan
    nights: list[Night] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    # What somebody has to enter, so that it can be sold: "price" from ``missing_day`` on, or "charge".
    missing: str | None = None
    missing_day: date | None = None
    terms: Terms = field(default_factory=Terms)

    @property
    def total(self) -> Decimal | None:
        if self.problems:
            return None
        return sum((night.total for night in self.nights), Decimal(0))

    @property
    def full_price_for(self) -> int | None:
        return next((night.full_price_for for night in self.nights if night.full_price_for), None)

    @property
    def conditions(self) -> list[str]:
        """When it is paid and what a cancellation costs, if it is booked today."""
        if self.problems or not self.nights:
            return []
        prices = [night.total for night in self.nights]
        return conditions(self.terms, prices, arrival=self.nights[0].day, booked_on=timezone.localdate())


class PriceError(Exception):
    """The price of a night is not complete."""


# --------------------------------------------------------------------------
# Guests
# --------------------------------------------------------------------------
@dataclass
class Party:
    """The guests by age group, in the order in which they take the regular places."""

    adult_group: AgeGroup
    groups: list[AgeGroup]

    @property
    def adults(self) -> int:
        return self.groups.count(self.adult_group)

    @property
    def children(self) -> int:
        return len(self.groups) - self.adults


def make_party(adults: int, children_ages: Iterable[int]) -> Party:
    """A child old enough for the last age group ("12 and older") is an adult."""
    age_groups = list(AgeGroup.objects.filter(is_active=True))
    adult_group = next((group for group in age_groups if group.to_age is None), None)
    if adult_group is None:
        raise ValidationError({"adults": _("There is no active age group without an end age.")})
    groups = [adult_group] * adults
    for age in sorted(children_ages, reverse=True):
        group = next((g for g in age_groups if g.includes(age)), None)
        if group is None:
            raise ValidationError(
                {"children_ages": _("There is no active age group for %(age)s years.") % {"age": age}}
            )
        groups.append(group)
    return Party(adult_group, groups)


def _fits(room_type: RoomType, party: Party) -> bool:
    return (
        party.adults <= room_type.max_adults
        and party.children <= room_type.max_children
        and len(party.groups) <= room_type.max_occupancy
    )


# --------------------------------------------------------------------------
# One night
# --------------------------------------------------------------------------
def _best(adjustments: Iterable[Adjustment], room_type: RoomType, day: date) -> Adjustment | None:
    """The most precise one: for this room type before all types, for a period before the whole year."""
    suitable = [
        item for item in adjustments if item.room_type_id in (None, room_type.pk) and item.covers(day)
    ]
    return max(
        suitable,
        key=lambda item: (item.room_type_id is not None, item.valid_from is not None),
        default=None,
    )


@dataclass
class PlanRules:
    discounts: list[OccupancyDiscount] = field(default_factory=list)
    charges: list[ExtraPersonCharge] = field(default_factory=list)
    child_discounts: list[ChildDiscount] = field(default_factory=list)

    def discount(self, guests: int, room_type: RoomType, day: date) -> OccupancyDiscount | None:
        return _best((item for item in self.discounts if item.guests == guests), room_type, day)

    def charge(self, group: AgeGroup, room_type: RoomType, day: date) -> ExtraPersonCharge | None:
        return _best((item for item in self.charges if item.age_group_id == group.pk), room_type, day)

    def child_discount(self, group: AgeGroup, room_type: RoomType, day: date) -> ChildDiscount | None:
        return _best((item for item in self.child_discounts if item.age_group_id == group.pk), room_type, day)


def _discount_amount(
    guests: int, room_price: Decimal, room_type: RoomType, day: date, rules: PlanRules
) -> Decimal | None:
    """For fewer guests than the regular places. Never below zero, even if it is more than the price."""
    discount = rules.discount(guests, room_type, day)
    return min(discount.amount_of(room_price), room_price) if discount else None


def _child_lines(
    day: date, room_price: Decimal, room_type: RoomType, paying: list[AgeGroup], adults: int, rules: PlanRules
) -> list[Line]:
    """What is taken off for the children on regular places."""
    places = room_type.standard_occupancy
    if adults >= places:
        return []

    def off(guests: int) -> Decimal:
        return (
            (_discount_amount(guests, room_price, room_type, day, rules) or Decimal(0))
            if guests < places
            else Decimal(0)
        )

    # A child must not make the room cheaper than it is for the adults alone.
    left = max(off(adults) - off(len(paying)), Decimal(0))
    lines = []
    for group in paying[adults:places]:
        discount = rules.child_discount(group, room_type, day)
        amount = min(discount.amount_for(room_price, places), left) if discount else Decimal(0)
        if amount:
            lines.append(Line("child", -amount, age_group=group))
            left -= amount
    return lines


def price_night(day: date, room_price: Decimal, room_type: RoomType, party: Party, rules: PlanRules) -> Night:
    charges = {group.pk: rules.charge(group, room_type, day) for group in party.groups}

    def is_free(group: AgeGroup) -> bool:
        charge = charges[group.pk]
        return group != party.adult_group and charge is not None and charge.value == 0

    paying = [group for group in party.groups if not is_free(group)]
    lines = [Line("room", room_price)]
    full_price_for = None

    if len(paying) < room_type.standard_occupancy:
        amount = _discount_amount(len(paying), room_price, room_type, day, rules)
        if amount is None:
            full_price_for = len(paying)
        else:
            lines.append(Line("discount", -amount, guests=len(paying)))
    lines += _child_lines(day, room_price, room_type, paying, party.adults, rules)

    extra: Counter = Counter()
    for group in paying[room_type.standard_occupancy :]:
        charge = charges[group.pk]
        extra[group.pk] += 1
        if charge is None:
            name = group.name_in(get_language())
            raise PriceError(_("There is no charge for an extra guest “%(name)s”.") % {"name": name})
        is_included = extra[group.pk] <= charge.free_guests
        lines.append(
            Line("extra", Decimal(0) if is_included else charge.amount_of(room_price), age_group=group)
        )
    return Night(day, lines, full_price_for)


# --------------------------------------------------------------------------
# The whole stay
# --------------------------------------------------------------------------
def _offer(room_type, rate_plan, days, party, prices, rules) -> Offer:
    offer = Offer(room_type, rate_plan)
    if not _fits(room_type, party):
        offer.problems.append(_("The guests are too many for this room type."))
        return offer
    missing = [day for day in days if prices.get((rate_plan.pk, room_type.pk, day)) is None]
    if missing:
        offer.missing, offer.missing_day = "price", missing[0]
        offer.problems.append(
            _("There is no price for %(count)s of the nights, the first one is %(day)s.")
            % {"count": len(missing), "day": date_format(missing[0], "SHORT_DATE_FORMAT")}
        )
        return offer
    try:
        offer.nights = [
            price_night(day, prices[rate_plan.pk, room_type.pk, day], room_type, party, rules) for day in days
        ]
    except PriceError as error:
        offer.missing = "charge"
        offer.problems.append(str(error))
    return offer


def _calculate(room_types: list, plans: list, days: list[date], party: Party) -> list[Offer]:
    rates = DailyRate.objects.filter(
        rate_plan__in=plans, room_type__in=room_types, day__gte=min(days), day__lte=max(days)
    )
    prices = {(rate.rate_plan_id, rate.room_type_id, rate.day): rate.price for rate in rates}
    rules = {plan.pk: PlanRules() for plan in plans}
    for discount in OccupancyDiscount.objects.filter(rate_plan__in=plans):
        rules[discount.rate_plan_id].discounts.append(discount)
    for charge in ExtraPersonCharge.objects.filter(rate_plan__in=plans):
        rules[charge.rate_plan_id].charges.append(charge)
    for discount in ChildDiscount.objects.filter(rate_plan__in=plans):
        rules[discount.rate_plan_id].child_discounts.append(discount)
    return [
        _offer(room_type, plan, days, party, prices, rules[plan.pk])
        for room_type in room_types
        for plan in plans
    ]


def check_stay(arrival: date, departure: date) -> None:
    if departure <= arrival:
        raise ValidationError({"departure": _("The departure must be after the arrival.")})
    if (departure - arrival).days > MAX_NIGHTS:
        raise ValidationError({"departure": _("The stay is longer than a year.")})


def calculate_offers(
    hotel: Property, *, arrival: date, departure: date, adults: int, children_ages: Iterable[int] = ()
) -> list[Offer]:
    """Every active room type under every active plan of the hotel, the cheapest first."""
    check_stay(arrival, departure)
    party = make_party(adults, children_ages)
    days = [arrival + timedelta(days=number) for number in range((departure - arrival).days)]
    room_types = list(RoomType.objects.filter(property=hotel, is_active=True).prefetch_related("amenities"))
    plans = list(RatePlan.objects.filter(property=hotel, is_active=True).select_related("policy"))
    offers = _calculate(room_types, plans, days, party)
    default = default_policy(hotel.pk)
    for offer in offers:
        offer.terms = terms_of(offer.rate_plan.policy or default)
    # Those without a price are last.
    return sorted(offers, key=lambda o: (o.total is None, o.total or 0, o.room_type.name, o.rate_plan.name))


def calculate_nights(
    room_type: RoomType, rate_plan: RatePlan, days: list[date], *, adults: int, children_ages: Iterable[int]
) -> Offer:
    """The given nights in one room type under one plan. Refuses guests who do not fit."""
    party = make_party(adults, children_ages)
    if not _fits(room_type, party):
        raise ValidationError({"adults": _("The guests are too many for this room type.")})
    if not days:
        return Offer(room_type, rate_plan)
    (offer,) = _calculate([room_type], [rate_plan], days, party)
    return offer
