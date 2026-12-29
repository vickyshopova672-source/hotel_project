"""How the price of a stay adds up. Amounts are written out, not calculated with the same code."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.nomenclatures.models import AgeGroup, MealPlan
from apps.pricing.calculator import calculate_offers
from apps.pricing.models import ChildDiscount, ExtraPersonCharge, OccupancyDiscount, RatePlan
from apps.pricing.services import set_prices
from apps.rooms.models import RoomType

pytestmark = pytest.mark.django_db
D = Decimal
MONDAY = date(2027, 7, 5)
EVERY_DAY = range(1, 8)


@pytest.fixture
def double(hotel):
    return RoomType.objects.create(
        property=hotel,
        name="Double",
        code="DBL",
        standard_occupancy=2,
        max_adults=3,
        max_children=2,
        max_occupancy=4,
    )


@pytest.fixture
def plan(hotel, double):
    plan = RatePlan.objects.create(property=hotel, name="BB", code="BB", meal_plan=MealPlan.objects.first())
    july = {"date_from": date(2027, 7, 1), "date_to": date(2027, 7, 31)}
    set_prices(plan, **july, weekdays=EVERY_DAY, prices={double: D("100.00")})
    return plan


@pytest.fixture
def ages():
    return {group.name: group for group in AgeGroup.objects.all()}  # 0-1, 2-11, 12+


def charge(plan, group, value, mode="amount", **extra):
    return ExtraPersonCharge.objects.create(rate_plan=plan, age_group=group, value=value, mode=mode, **extra)


def discount(plan, guests, value, mode="amount", **extra):
    return OccupancyDiscount.objects.create(rate_plan=plan, guests=guests, value=value, mode=mode, **extra)


def offer(plan, adults=2, children=(), arrival=MONDAY, departure=date(2027, 7, 6)):
    (result,) = calculate_offers(
        plan.property, arrival=arrival, departure=departure, adults=adults, children_ages=children
    )
    return result


def total(plan, *args, **kwargs):
    result = offer(plan, *args, **kwargs)
    assert result.problems == []
    return result.total


def test_regular_places_cost_the_daily_price(plan, double):
    assert total(plan) == D("100.00")
    weekend = {"date_from": date(2027, 7, 9), "date_to": date(2027, 7, 10)}
    set_prices(plan, **weekend, weekdays=EVERY_DAY, prices={double: D("130.50")})
    # Thu 100 + Fri 130.50 + Sat 130.50 + Sun 100; the night of the departure is not paid.
    stay = offer(plan, arrival=date(2027, 7, 8), departure=date(2027, 7, 12))
    assert stay.total == D("461.00")
    assert [night.day.day for night in stay.nights] == [8, 9, 10, 11]


def test_fewer_guests(plan):
    assert total(plan, adults=1) == D("100.00")  # no discount is defined
    assert offer(plan, adults=1).full_price_for == 1  # and the reception is told so
    assert offer(plan, adults=2).full_price_for is None
    discount(plan, 1, D("20"))
    assert total(plan, adults=1) == D("80.00")
    assert offer(plan, adults=1).full_price_for is None
    assert total(plan, adults=2) == D("100.00")


def test_discount_is_never_more_than_the_price(plan):
    discount(plan, 1, D("500"))
    assert total(plan, adults=1) == D("0.00")


def test_percent_is_rounded_to_a_cent(plan, double):
    set_prices(plan, date_from=MONDAY, date_to=MONDAY, weekdays=EVERY_DAY, prices={double: D("99.99")})
    discount(plan, 1, D("12.50"), "percent")  # 12.49875
    assert total(plan, adults=1) == D("87.49")
    charge(plan, AgeGroup.objects.get(to_age=None), D("12.50"), "percent")
    assert total(plan, adults=3) == D("112.49")


def test_guests_above_the_regular_places(plan, ages):
    charge(plan, ages["Възрастен"], D("40"))
    charge(plan, ages["Дете"], D("25"))
    assert total(plan, adults=3) == D("140.00")
    assert total(plan, adults=2, children=[5]) == D("125.00")
    assert total(plan, adults=2, children=[5, 8]) == D("150.00")
    # The child takes a regular place and pays nothing extra.
    assert total(plan, adults=1, children=[5]) == D("100.00")
    # Twelve is already an adult, so the five-year-old is the extra guest.
    assert total(plan, adults=1, children=[5, 12]) == D("125.00")


def test_first_extra_guests_are_free(plan, double, ages):
    double.max_adults, double.max_children, double.max_occupancy = 5, 3, 8
    double.save()
    charge(plan, ages["Възрастен"], D("30"), free_guests=1)
    charge(plan, ages["Дете"], D("0"))
    assert [total(plan, adults=count) for count in (2, 3, 4, 5)] == [100, 100, 130, 160]
    assert total(plan, adults=2, children=[5, 8]) == 100
    assert total(plan, adults=3, children=[5]) == 100
    assert total(plan, adults=4, children=[5, 8]) == 130  # the children do not use up the free place
    (night,) = offer(plan, adults=4).nights
    assert [(line.kind, line.amount) for line in night.lines] == [("room", 100), ("extra", 0), ("extra", 30)]


def test_free_guests_are_counted_by_age_group(plan, double, ages):
    double.max_adults, double.max_occupancy = 4, 6
    double.save()
    charge(plan, ages["Възрастен"], D("30"), free_guests=1)
    charge(plan, ages["Дете"], D("20"), "percent", free_guests=1)
    assert total(plan, adults=4, children=[5, 8]) == 150  # one adult 30 and one child 20


def test_free_children_do_not_count(plan, ages):
    charge(plan, ages["Бебе"], D("0"))
    charge(plan, ages["Дете"], D("25"))
    discount(plan, 1, D("20"))
    assert total(plan, adults=2, children=[0]) == D("100.00")
    assert total(plan, adults=1, children=[0]) == D("80.00")
    assert total(plan, adults=1, children=[0, 5]) == D("100.00")


@pytest.fixture
def triple(hotel, plan, double):
    """The prices that the owner approved: 110 for three, 75 for two, 55 for one."""
    RoomType.objects.filter(pk=double.pk).update(is_active=False)
    room_type = RoomType.objects.create(
        property=hotel,
        name="Triple",
        code="TRP",
        standard_occupancy=3,
        max_adults=3,
        max_children=2,
        max_occupancy=3,
    )
    july = {"date_from": date(2027, 7, 1), "date_to": date(2027, 7, 31)}
    set_prices(plan, **july, weekdays=EVERY_DAY, prices={room_type: D("110.00")})
    return room_type


def child_discount(plan, group, value, mode="percent", **extra):
    return ChildDiscount.objects.create(rate_plan=plan, age_group=group, value=value, mode=mode, **extra)


def test_child_on_a_regular_place(plan, triple, ages):
    discount(plan, 2, D("35"))
    discount(plan, 1, D("55"))
    child_discount(plan, ages["Дете"], D("50"))
    # A place costs 110 / 3 = 36.67; the half of it is 18.33, in whole euro 18.
    assert total(plan, adults=2, children=[8]) == D("92.00")
    night = offer(plan, adults=2, children=[8]).nights[0]
    assert [(line.kind, line.amount) for line in night.lines] == [("room", D("110.00")), ("child", D("-18"))]
    assert night.lines[1].age_group == ages["Дете"]
    assert total(plan, adults=1, children=[8]) == D("57.00")  # 110 - 35 - 18
    assert total(plan, adults=2) == D("75.00")
    assert total(plan, adults=3) == D("110.00")
    assert total(plan, adults=2, children=[1]) == D("110.00")  # a baby has a group of its own


def test_two_children_on_regular_places(plan, triple, ages):
    discount(plan, 1, D("55"))
    child_discount(plan, ages["Дете"], D("50"))
    assert total(plan, adults=1, children=[8, 9]) == D("74.00")  # 110 - 18 - 18
    ChildDiscount.objects.update(value=D("100"))  # 37 for each: only 55 is left to take off
    lines = offer(plan, adults=1, children=[8, 9]).nights[0].lines
    assert [line.amount for line in lines] == [D("110.00"), D("-37"), D("-18.00")]


def test_a_child_never_makes_the_room_cheaper_than_for_the_adults_alone(plan, triple, ages):
    child_discount(plan, ages["Дете"], D("50"))
    # Two adults pay for the whole room, so there is nothing to take off.
    assert total(plan, adults=2) == total(plan, adults=2, children=[8]) == D("110.00")
    discount(plan, 2, D("10"))
    assert total(plan, adults=2) == total(plan, adults=2, children=[8]) == D("100.00")


def test_child_discount_as_an_amount(plan, triple, ages):
    discount(plan, 2, D("35"))
    child_discount(plan, ages["Дете"], D("12.50"), "amount")
    assert total(plan, adults=2, children=[8]) == D("97.50")


def test_child_on_an_extra_bed_gets_no_discount(plan, ages):
    discount(plan, 1, D("20"))
    charge(plan, ages["Дете"], D("15"))
    child_discount(plan, ages["Дете"], D("50"))
    assert total(plan, adults=2, children=[8]) == D("115.00")
    # One child on the free regular place and the other on the extra bed.
    assert total(plan, adults=1, children=[8, 9]) == D("95.00")  # 100 - 20 + 15: half would be 25
    assert total(plan, adults=1, children=[8]) == D("80.00")


def test_the_most_precise_child_discount_is_used(plan, triple, ages):
    discount(plan, 2, D("90"))
    child_discount(plan, ages["Дете"], D("50"))
    child_discount(plan, ages["Дете"], D("100"), room_type=triple)
    assert total(plan, adults=2, children=[8]) == D("73.00")


def test_the_most_precise_rule_is_used(plan, double, ages):
    child = ages["Дете"]
    summer = {"valid_from": date(2027, 7, 6), "valid_to": date(2027, 7, 6)}
    nights = {"children": [5], "arrival": MONDAY, "departure": date(2027, 7, 8)}
    charge(plan, child, D("10"))
    assert total(plan, **nights) == D("330.00")
    charge(plan, child, D("30"), **summer)  # only on the 6th
    assert total(plan, **nights) == D("350.00")
    charge(plan, child, D("15"), room_type=double)  # before the rules for all types
    assert total(plan, **nights) == D("345.00")
    charge(plan, child, D("50"), room_type=double, **summer)
    assert total(plan, **nights) == D("380.00")


def test_what_cannot_be_sold_says_why(plan, double):
    assert "Гостите са повече" in offer(plan, adults=4).problems[0]
    assert "Гостите са повече" in offer(plan, adults=1, children=[1, 2, 3]).problems[0]
    assert offer(plan, adults=4).missing is None  # nothing to enter: they do not fit
    extra = offer(plan, adults=3)
    assert "Няма доплащане" in extra.problems[0] and extra.missing == "charge"
    set_prices(plan, date_from=MONDAY, date_to=MONDAY, weekdays=EVERY_DAY, prices={double: None})
    stopped = offer(plan, departure=date(2027, 7, 8))
    assert stopped.total is None
    assert "за 1 от нощувките" in stopped.problems[0]
    assert (stopped.missing, stopped.missing_day) == ("price", MONDAY)


def test_offers_are_sorted_by_price(hotel, plan, double):
    cheap = RatePlan.objects.create(property=hotel, name="Cheap", code="C", meal_plan=plan.meal_plan)
    empty = RatePlan.objects.create(property=hotel, name="A", code="A", meal_plan=plan.meal_plan)
    RatePlan.objects.create(property=hotel, name="Off", code="O", meal_plan=plan.meal_plan, is_active=False)
    set_prices(cheap, date_from=MONDAY, date_to=MONDAY, weekdays=EVERY_DAY, prices={double: D("90")})
    offers = calculate_offers(hotel, arrival=MONDAY, departure=date(2027, 7, 6), adults=2)
    assert [item.rate_plan for item in offers] == [cheap, plan, empty]


def test_number_of_queries_does_not_grow(plan, django_assert_max_num_queries):
    for number in range(5):
        RoomType.objects.create(
            property=plan.property,
            name=f"T{number}",
            code=f"T{number}",
            standard_occupancy=2,
            max_adults=2,
            max_occupancy=2,
        )
    with django_assert_max_num_queries(9):
        calculate_offers(plan.property, arrival=MONDAY, departure=date(2027, 7, 31), adults=2)


def test_dates_and_ages_are_checked(plan, ages):
    with pytest.raises(ValidationError) as error:
        offer(plan, departure=MONDAY)
    assert "departure" in error.value.message_dict
    AgeGroup.objects.filter(pk=ages["Дете"].pk).update(is_active=False)
    with pytest.raises(ValidationError) as error:
        offer(plan, children=[5])
    assert "children_ages" in error.value.message_dict
