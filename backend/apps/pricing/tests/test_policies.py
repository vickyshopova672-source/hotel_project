from datetime import date
from decimal import Decimal as D

import pytest

from apps.conftest import client_for
from apps.nomenclatures.models import MealPlan
from apps.organizations.models import Property
from apps.pricing import services
from apps.pricing.models import PaymentPolicy, RatePlan
from apps.pricing.policies import Share, Step, Terms, conditions, describe

API = "/api/v1/"
NIGHTS = [D(75), D(75), D(75)]
ARRIVAL = date(2027, 3, 25)
BOOKED = date(2027, 2, 1)
FIRST = Share("nights", 1)
WHOLE = Share("whole")
STANDARD = Terms(prepay=FIRST, days_before=7, steps=(Step(7, FIRST),))
NON_REFUNDABLE = Terms(prepay=WHOLE, days_after=1, is_refundable=False, steps=(), no_show=WHOLE)


# --------------------------------------------------------------------------
# Amounts and dates
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("share", "amount"),
    [
        (Share(), "0"),
        (FIRST, "70"),
        (Share("nights", 2), "150.10"),
        (Share("nights", 9), "240.10"),  # more than the stay has
        (Share("percent", 33), "79.23"),
        (WHOLE, "240.10"),
    ],
)
def test_part_of_the_stay(share, amount):
    assert share.of([D("70.00"), D("80.10"), D("90.00")]) == D(amount)


@pytest.mark.parametrize(
    ("after", "before", "booked", "due"),
    [
        (None, 7, BOOKED, date(2027, 3, 18)),
        (1, None, BOOKED, date(2027, 2, 2)),
        (7, 14, BOOKED, date(2027, 2, 8)),  # the earlier one
        (60, 14, BOOKED, date(2027, 3, 11)),
        (0, None, BOOKED, BOOKED),
        (None, 7, date(2027, 3, 18), date(2027, 3, 18)),  # the last day
        (None, 7, date(2027, 3, 19), ARRIVAL),  # already passed
        (3, None, date(2027, 3, 24), ARRIVAL),  # never after the arrival
        (None, 7, ARRIVAL, ARRIVAL),  # from the street
    ],
)
def test_when_the_prepayment_is_due(after, before, booked, due):
    terms = Terms(prepay=FIRST, days_after=after, days_before=before)
    prepayment = terms.prepayment(NIGHTS, arrival=ARRIVAL, booked_on=booked)
    assert (prepayment.amount, prepayment.due) == (D(75), due)


def test_cost_of_a_cancellation_grows_by_steps():
    terms = Terms(steps=(Step(14, Share("percent", 20)), Step(7, FIRST), Step(2, WHOLE)))
    days = {11: 0, 12: 45, 18: 45, 19: 75, 23: 75, 24: 225, 25: 225}
    for day, amount in days.items():
        assert terms.penalty(NIGHTS, arrival=ARRIVAL, on=date(2027, 3, day)) == amount, day
    assert terms.penalty(NIGHTS, arrival=ARRIVAL, on=ARRIVAL, no_show=True) == 75


def test_non_refundable_costs_everything():
    assert NON_REFUNDABLE.penalty(NIGHTS, arrival=ARRIVAL, on=BOOKED) == 225
    assert NON_REFUNDABLE.penalty(NIGHTS, arrival=ARRIVAL, on=ARRIVAL, no_show=True) == 225


def test_terms_are_copied_and_read_back():
    for terms in (Terms(), STANDARD, NON_REFUNDABLE):
        assert Terms.from_dict(terms.to_dict()) == terms
    assert Terms.from_dict({}) == Terms()


# --------------------------------------------------------------------------
# In words
# --------------------------------------------------------------------------
def test_conditions_say_dates_and_amounts():
    assert conditions(STANDARD, NIGHTS, arrival=ARRIVAL, booked_on=BOOKED) == [
        "Платете 75 € до 18.03.2027.",
        "Безплатен отказ до 18.03.2027.",
        "При отказ от 19.03.2027 се дължат 75 €.",
        "При неявяване се дължат 75 €.",
    ]
    assert conditions(NON_REFUNDABLE, NIGHTS, arrival=ARRIVAL, booked_on=BOOKED) == [
        "Платете 225 € до 02.02.2027.",
        "Невъзстановима: при отказ или неявяване се дължат 225 €.",
    ]


def test_what_has_passed_is_not_promised():
    assert conditions(STANDARD, NIGHTS, arrival=ARRIVAL, booked_on=date(2027, 3, 24)) == [
        "Платете 75 € при настаняването.",
        "При отказ сега се дължат 75 €.",
        "При неявяване се дължат 75 €.",
    ]
    terms = Terms(steps=(Step(14, FIRST), Step(7, Share("percent", 50)), Step(2, WHOLE)))
    assert conditions(terms, NIGHTS, arrival=ARRIVAL, booked_on=date(2027, 3, 20)) == [
        "Без предплащане: плаща се на място.",
        "При отказ сега се дължат 112,50 €.",
        "При отказ от 24.03.2027 се дължат 225 €.",
        "При неявяване се дължат 75 €.",
    ]


def test_description_has_no_dates():
    assert describe(STANDARD) == [
        "Предплащане: първата нощувка, до 7 дни преди пристигането.",
        "Безплатен отказ до 7 дни преди пристигането.",
        "При отказ по-късно от 7 дни преди пристигането се дължи: първата нощувка.",
        "При неявяване се дължи: първата нощувка.",
    ]
    assert describe(Terms())[1] == "Безплатен отказ до деня на пристигането."
    assert "до 1 ден след резервацията" in describe(NON_REFUNDABLE)[0]


def test_words_for_giving_up_and_for_the_rest():
    terms = Terms(prepay=FIRST, days_before=7, release_unpaid=True, rest_days_before=2)
    assert describe(terms)[:3] == [
        "Предплащане: първата нощувка, до 7 дни преди пристигането.",
        "Ако не се плати навреме, резервацията изгаря и стаята се освобождава.",
        "Остатъкът се плаща до 2 дни преди пристигането.",
    ]
    assert conditions(terms, NIGHTS, arrival=ARRIVAL, booked_on=BOOKED)[:2] == [
        "Платете 75 € до 18.03.2027, иначе резервацията изгаря.",
        "Платете остатъка до 23.03.2027.",
    ]
    # From the street: everything is paid on arrival and nothing is given up.
    assert (
        conditions(terms, NIGHTS, arrival=ARRIVAL, booked_on=ARRIVAL)[0] == "Платете 75 € при настаняването."
    )
    assert Terms.from_dict(terms.to_dict()) == terms


# --------------------------------------------------------------------------
# The list of a hotel
# --------------------------------------------------------------------------
def post(client, path, data=None, status=201):
    response = client.post(f"{API}{path}/", data, format="json")
    assert response.status_code == status, response.json()
    return response.json()


def errors(client, path, data):
    return post(client, path, data, 400)["error"]["details"]


@pytest.fixture
def ready(hotel):
    services.create_ready_policies(hotel)
    return {policy.name_in("en"): policy for policy in PaymentPolicy.objects.filter(property=hotel)}


@pytest.fixture
def policy_data(hotel):
    return {
        "property": str(hotel.public_id),
        "name": "Лято",
        "prepay_kind": "percent",
        "prepay_value": 30,
        "prepay_days_after": 7,
        "steps": [{"days": 3, "kind": "nights", "value": 1}, {"days": 14, "kind": "percent", "value": 30}],
        "no_show_kind": "whole",
    }


pytestmark = pytest.mark.django_db


def test_new_hotel_starts_with_three_policies(boss):
    post(boss, "properties", {"name": "Нов хотел"})
    policies = PaymentPolicy.objects.filter(property=Property.objects.get(name="Нов хотел"))
    assert {(p.name, p.is_default) for p in policies} == {
        ("Плащане на място", True),
        ("Стандартна", False),
        ("Невъзстановима", False),
    }


def test_policy_is_saved_in_order_and_explained(boss, ready, policy_data):
    saved = post(boss, "payment-policies", policy_data)
    assert [step["days"] for step in saved["steps"]] == [14, 3]
    assert saved["description"][0] == "Предплащане: 30% от престоя, до 7 дни след резервацията."
    assert (saved["is_default"], saved["no_show_value"]) == (False, 0)
    assert "name" in errors(boss, "payment-policies", policy_data)


def test_what_does_not_apply_is_cleared(boss, ready, policy_data):
    data = {**policy_data, "prepay_kind": "none", "is_refundable": False}
    saved = post(boss, "payment-policies", data)
    assert (saved["prepay_value"], saved["prepay_days_after"], saved["steps"]) == (0, None, [])
    assert saved["no_show_kind"] == "whole"


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"prepay_days_after": None}, "prepay_days_before"),
        ({"prepay_value": 101}, "prepay_value"),
        ({"prepay_kind": "nights", "prepay_value": 0}, "prepay_value"),
        ({"steps": []}, "steps"),
        ({"steps": [{"days": day, "kind": "whole"} for day in (1, 2, 3, 4)]}, "steps"),
        ({"steps": [{"days": 3, "kind": "whole"}, {"days": 3, "kind": "nights", "value": 1}]}, "steps"),
        ({"steps": [{"days": 3, "kind": "percent", "value": 0}]}, "steps"),
        ({"no_show_kind": "nights", "no_show_value": 0}, "no_show_value"),
    ],
)
def test_impossible_conditions(boss, ready, policy_data, change, field):
    assert field in errors(boss, "payment-policies", {**policy_data, **change})
    terms = {**policy_data, **change}
    assert field in errors(boss, "payment-policies/preview", terms)


def test_preview_shows_an_example_and_saves_nothing(boss, policy_data):
    preview = post(boss, "payment-policies/preview", policy_data, 200)
    assert len(preview["description"]) == 5
    assert (preview["example"]["night_price"], preview["example"]["total"]) == ("75.00", "225.00")
    assert preview["example"]["conditions"][0].startswith("Платете 67,50 € до ")
    assert not PaymentPolicy.objects.exists()


def test_there_is_always_one_default_policy(boss, ready):
    old, new = ready["Pay at the hotel"], ready["Standard"]
    url = f"{API}payment-policies/{{}}/"
    for change in ({"is_default": False}, {"is_active": False}):
        assert boss.patch(url.format(old.public_id), change, format="json").status_code == 400
    assert boss.delete(url.format(old.public_id)).json()["error"]["code"] == "default_policy"
    assert boss.patch(url.format(new.public_id), {"is_default": True}, format="json").status_code == 200
    old.refresh_from_db()
    assert not old.is_default
    assert boss.delete(url.format(old.public_id)).status_code == 204
    assert boss.post(url.format(old.public_id) + "restore/").status_code == 200


def test_plan_uses_its_own_or_the_default_policy(boss, hotel, other_hotel, ready):
    data = {
        "property": str(hotel.public_id),
        "name": "BB",
        "code": "BB",
        "meal_plan": str(MealPlan.objects.first().public_id),
    }
    plan = post(boss, "rate-plans", data)
    assert (plan["policy"], plan["policy_name"]) == (None, "Плащане на място")
    assert plan["conditions"][0] == "Без предплащане: плаща се на място."

    url, standard = f"{API}rate-plans/{plan['id']}/", ready["Standard"]
    changed = boss.patch(url, {"policy": str(standard.public_id)}, format="json").json()
    assert (changed["policy_name"], len(changed["conditions"])) == ("Стандартна", 4)
    assert boss.delete(f"{API}payment-policies/{standard.public_id}/").status_code == 409

    services.create_ready_policies(other_hotel)
    foreign = PaymentPolicy.objects.filter(property=other_hotel).first()
    assert boss.patch(url, {"policy": str(foreign.public_id)}, format="json").status_code == 400
    # One that is not active stays where it is used, but cannot be chosen.
    PaymentPolicy.objects.filter(pk=standard.pk).update(is_active=False)
    assert boss.patch(url, {"description": "x"}, format="json").status_code == 200
    RatePlan.objects.update(policy=None)
    assert boss.patch(url, {"policy": str(standard.public_id)}, format="json").status_code == 400


def test_policy_rights(hotel, other_hotel, ready, policy_data, make_manager):
    viewer = client_for(make_manager("v@example.com", properties=[hotel], codes=["prices.view"]))
    stranger = client_for(
        make_manager("s@example.com", properties=[other_hotel], codes=["prices.view", "prices.manage"])
    )
    nobody = client_for(make_manager("n@example.com", properties=[hotel], codes=["companies.view"]))
    post(viewer, "payment-policies", policy_data, 403)
    post(viewer, "payment-policies/preview", policy_data, 200)
    post(nobody, "payment-policies/preview", policy_data, 403)
    assert nobody.get(f"{API}payment-policies/").status_code == 403
    # Names for the drop-down lists are for everybody.
    assert len(nobody.get(f"{API}payment-policies/options/").json()) == 3
    assert stranger.get(f"{API}payment-policies/{ready['Standard'].public_id}/").status_code == 404
    assert "property" in errors(stranger, "payment-policies", policy_data)


def test_giving_up_and_the_rest_need_a_prepayment(boss, policy_data):
    data = {**policy_data, "release_unpaid": True, "rest_days_before": 2}
    body = post(boss, "payment-policies", data)
    assert (body["release_unpaid"], body["rest_days_before"]) == (True, 2)
    path = f"payment-policies/{body['id']}"
    response = boss.patch(f"{API}{path}/", {"prepay_kind": "whole"}, format="json").json()
    assert (response["release_unpaid"], response["rest_days_before"]) == (True, None)
    response = boss.patch(f"{API}{path}/", {"prepay_kind": "none"}, format="json").json()
    assert (response["release_unpaid"], response["prepay_days_after"]) == (False, None)
    wrong = {**data, "name": "Обратно", "prepay_days_before": 5, "rest_days_before": 9}
    assert "rest_days_before" in errors(boss, "payment-policies", wrong)
