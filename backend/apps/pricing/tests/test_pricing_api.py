from datetime import date

import pytest

from apps.conftest import client_for
from apps.nomenclatures.models import AgeGroup, Amenity, MealPlan
from apps.pricing.models import DailyRate, RateChange, RatePlan
from apps.rooms.models import RoomType

pytestmark = pytest.mark.django_db
API = "/api/v1/"
JULY = {"date_from": "2027-07-01", "date_to": "2027-07-31"}
ALL_WEEK = [1, 2, 3, 4, 5, 6, 7]


def make_type(hotel, code="DBL", standard=2):
    return RoomType.objects.create(
        property=hotel, code=code, name=code, standard_occupancy=standard, max_adults=3, max_occupancy=3
    )


@pytest.fixture
def double(hotel):
    return make_type(hotel)


@pytest.fixture
def meal():
    return MealPlan.objects.get(code="BB")


@pytest.fixture
def plan(hotel, meal):
    return RatePlan.objects.create(property=hotel, name="Standard", code="STD", meal_plan=meal)


def post(client, path, data=None):
    return client.post(f"{API}{path}/", data, format="json")


def errors(response):
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


def set_prices(client, plan, prices, weekdays=ALL_WEEK, **period):
    rows = [{"room_type": str(room_type.public_id), "price": price} for room_type, price in prices.items()]
    data = {**JULY, **period, "weekdays": weekdays, "prices": rows}
    return post(client, f"rate-plans/{plan.public_id}/set-prices", data)


def prices(client, plan, **period):
    response = client.get(f"{API}rate-plans/{plan.public_id}/prices/", {**JULY, **period})
    assert response.status_code == 200, response.json()
    return {row["day"]: row["price"] for row in response.json()}


# --------------------------------------------------------------------------
# Plans
# --------------------------------------------------------------------------
def test_plan_rules(boss, hotel, other_hotel, meal):
    data = {
        "property": str(hotel.public_id),
        "name": "Без възстановяване",
        "code": "NR",
        "meal_plan": str(meal.public_id),
        "is_refundable": False,
        "free_cancellation_days": 5,
    }
    created = post(boss, "rate-plans", data)
    assert created.status_code == 201, created.json()
    assert created.json()["free_cancellation_days"] == 0
    assert set(errors(post(boss, "rate-plans", data))) & {"name", "code"}
    assert post(boss, "rate-plans", {**data, "property": str(other_hotel.public_id)}).status_code == 201
    MealPlan.objects.filter(pk=meal.pk).update(is_active=False)
    assert "meal_plan" in errors(post(boss, "rate-plans", {**data, "name": "X", "code": "X"}))


def test_plan_is_deleted_and_restored_with_its_prices(boss, plan, double):
    set_prices(boss, plan, {double: "100"})
    url = f"{API}rate-plans/{plan.public_id}/"
    assert boss.delete(url).status_code == 204
    assert boss.post(f"{url}restore/").status_code == 200
    assert len(prices(boss, plan)) == 31


# --------------------------------------------------------------------------
# Daily prices
# --------------------------------------------------------------------------
def test_season_with_weekend_prices(boss, superadmin, plan, double):
    assert set_prices(boss, plan, {double: "100"}).json() == {"nights": 31}
    assert set_prices(boss, plan, {double: "130"}, weekdays=[5, 6]).json() == {"nights": 10}
    result = prices(boss, plan)
    assert result["2027-07-01"] == "100.00"  # Thursday
    assert result["2027-07-02"] == "130.00"
    assert result["2027-07-03"] == "130.00"
    assert result["2027-07-04"] == "100.00"
    assert DailyRate.objects.count() == 31

    changes = boss.get(f"{API}rate-changes/", {"rate_plan": str(plan.public_id)}).json()["results"]
    assert [(row["price"], row["weekdays"]) for row in changes] == [("130.00", [5, 6]), ("100.00", ALL_WEEK)]
    assert changes[0]["created_by"] == superadmin.get_full_name()


def test_stopping_the_sale(boss, plan, double):
    set_prices(boss, plan, {double: "100"})
    set_prices(boss, plan, {double: None}, date_from="2027-07-10", date_to="2027-07-11")
    result = prices(boss, plan)
    assert len(result) == 29
    assert "2027-07-10" not in result
    set_prices(boss, plan, {double: "90"}, date_from="2027-07-10", date_to="2027-07-10")
    assert prices(boss, plan)["2027-07-10"] == "90.00"


def test_several_types_at_once_or_none(boss, plan, double, hotel, other_hotel):
    single = make_type(hotel, "SGL", 1)
    assert set_prices(boss, plan, {double: "100", single: "70"}).status_code == 200
    assert DailyRate.objects.count() == 62
    foreign = make_type(other_hotel)
    assert "prices" in errors(set_prices(boss, plan, {double: "1", foreign: "1"}))
    assert not DailyRate.objects.filter(price=1).exists()


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"date_to": "2027-06-30"}, "date_to"),
        ({"date_to": "2030-01-01"}, "date_to"),
        ({"weekdays": []}, "weekdays"),
        ({"weekdays": [8]}, "weekdays"),
        ({"date_to": "2027-07-01", "weekdays": [1]}, "weekdays"),
    ],
)
def test_wrong_season(boss, plan, double, change, field):
    assert field in errors(set_prices(boss, plan, {double: "100"}, **change))
    assert not RateChange.objects.exists()


def test_price_must_be_positive(boss, plan, double):
    assert set_prices(boss, plan, {double: "0"}).status_code == 400


# --------------------------------------------------------------------------
# Discounts and charges
# --------------------------------------------------------------------------
def test_discount_rules(boss, plan, double, other_hotel):
    data = {"rate_plan": str(plan.public_id), "guests": 1, "mode": "percent", "value": "20"}
    for_double = {**data, "room_type": str(double.public_id)}
    assert post(boss, "occupancy-discounts", data).status_code == 201
    assert "guests" in errors(post(boss, "occupancy-discounts", data))
    assert post(boss, "occupancy-discounts", for_double).status_code == 201
    assert "guests" in errors(post(boss, "occupancy-discounts", {**for_double, "guests": 2}))
    assert "value" in errors(post(boss, "occupancy-discounts", {**data, "guests": 3, "value": "101"}))
    foreign = {**data, "room_type": str(make_type(other_hotel).public_id)}
    assert "room_type" in errors(post(boss, "occupancy-discounts", foreign))


def test_charge_periods_do_not_overlap(boss, plan):
    child = AgeGroup.objects.get(name="Дете")
    data = {
        "rate_plan": str(plan.public_id),
        "age_group": str(child.public_id),
        "mode": "amount",
        "value": "150",
    }
    july = {**data, "valid_from": "2027-07-01", "valid_to": "2027-07-31"}
    whole_year = post(boss, "extra-person-charges", data)
    assert whole_year.status_code == 201, whole_year.json()
    created = post(boss, "extra-person-charges", july).json()
    late = {**july, "valid_from": "2027-07-31", "valid_to": None}
    assert "valid_from" in errors(post(boss, "extra-person-charges", late))
    assert "valid_from" in errors(post(boss, "extra-person-charges", {**data, "valid_to": "2027-01-01"}))
    reverse = {**july, "valid_to": "2027-06-01"}
    assert "valid_to" in errors(post(boss, "extra-person-charges", reverse))

    # A deleted one does not come back over a new one.
    url = f"{API}extra-person-charges/{created['id']}/"
    assert boss.delete(url).status_code == 204
    assert post(boss, "extra-person-charges", late).status_code == 201
    assert "valid_from" in errors(boss.post(f"{url}restore/"))


def test_child_discount_rules(boss, plan, double, other_hotel, make_manager):
    groups = {group.name: str(group.public_id) for group in AgeGroup.objects.all()}
    data = {
        "rate_plan": str(plan.public_id),
        "age_group": groups["Дете"],
        "mode": "percent",
        "value": "50",
    }
    created = post(boss, "child-discounts", data)
    assert created.status_code == 201, created.json()
    assert "age_group" in errors(post(boss, "child-discounts", data))
    adults = {**data, "age_group": groups["Възрастен"]}
    assert "age_group" in errors(post(boss, "child-discounts", adults))
    assert "value" in errors(
        post(boss, "child-discounts", {**data, "age_group": groups["Бебе"], "value": "101"})
    )
    foreign = {**data, "room_type": str(make_type(other_hotel).public_id)}
    assert "room_type" in errors(post(boss, "child-discounts", foreign))

    url = f"{API}child-discounts/{created.json()['id']}/"
    stranger = client_for(make_manager("s@example.com", properties=[other_hotel], codes=["prices.manage"]))
    assert stranger.patch(url, {"value": "10"}, format="json").status_code == 404
    reception = client_for(make_manager("r@example.com", properties=[plan.property], codes=["prices.view"]))
    assert reception.get(url).status_code == 200
    assert reception.patch(url, {"value": "10"}, format="json").status_code == 403

    # It blocks neither the room type nor the plan, and a deleted one does not come back over a new one.
    assert boss.delete(url).status_code == 204
    assert post(boss, "child-discounts", {**data, "room_type": str(double.public_id)}).status_code == 201
    assert post(boss, "child-discounts", data).status_code == 201
    assert "age_group" in errors(boss.post(f"{url}restore/"))
    assert boss.delete(f"{API}room-types/{double.public_id}/").status_code == 204
    assert boss.delete(f"{API}rate-plans/{plan.public_id}/").status_code == 204


# --------------------------------------------------------------------------
# Calculator and rights
# --------------------------------------------------------------------------
def test_quote(boss, hotel, plan, double):
    set_prices(boss, plan, {double: "100"})
    charge = {"rate_plan": str(plan.public_id), "mode": "amount", "value": "40"}
    charge["age_group"] = str(AgeGroup.objects.get(to_age=None).public_id)
    post(boss, "extra-person-charges", charge)
    stay = {"property": str(hotel.public_id), "arrival": "2027-07-05", "departure": "2027-07-07"}
    double.amenities.add(Amenity.objects.get(name="Балкон"))
    (offer,) = post(boss, "price-quotes", {**stay, "adults": 3}).json()
    assert offer["total"] == "280.00"
    assert offer["problems"] == []
    assert (offer["amenities"], offer["full_price_for"]) == (["Балкон"], None)
    assert offer["nights"][0]["lines"] == [
        {"kind": "room", "amount": "100.00", "guests": None, "age_group_name": None},
        {"kind": "extra", "amount": "40.00", "guests": None, "age_group_name": "Възрастен"},
    ]
    assert "adults" in errors(post(boss, "price-quotes", {**stay, "adults": 0}))
    assert "departure" in errors(post(boss, "price-quotes", {**stay, "adults": 1, "departure": "2027-07-05"}))


def test_rights_and_hotels(boss, hotel, other_hotel, plan, double, meal, make_manager):
    set_prices(boss, plan, {double: "100"})
    reception = client_for(make_manager("r@example.com", properties=[hotel], codes=["prices.view"]))
    stranger = client_for(
        make_manager("s@example.com", properties=[other_hotel], codes=["prices.view", "prices.manage"])
    )
    stay = {"arrival": str(date(2027, 7, 5)), "departure": str(date(2027, 7, 6)), "adults": 2}
    stay["property"] = str(hotel.public_id)

    assert len(prices(reception, plan)) == 31
    assert post(reception, "price-quotes", stay).status_code == 200
    assert set_prices(reception, plan, {double: "1"}).status_code == 403

    assert stranger.get(f"{API}rate-plans/").json()["count"] == 0
    assert stranger.get(f"{API}rate-changes/").json()["count"] == 0
    assert set_prices(stranger, plan, {double: "1"}).status_code == 404
    assert "property" in errors(post(stranger, "price-quotes", stay))

    nobody = client_for(make_manager("n@example.com", properties=[hotel], codes=["rooms.view"]))
    assert nobody.get(f"{API}rate-plans/").status_code == 403
    assert nobody.get(f"{API}rate-changes/").status_code == 403
    assert post(nobody, "price-quotes", stay).status_code == 403
