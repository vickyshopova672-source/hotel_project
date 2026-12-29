"""What happens with the received money after a cancellation or a no-show."""

import pytest

from apps.conftest import client_for
from apps.nomenclatures.models import PaymentMethod

from .helpers import API, day, errors, post, set_policy

pytestmark = pytest.mark.django_db
# Arrival in 10 days; two nights of 100 € for each room.
LATE = {"steps": [{"days": 14, "kind": "nights", "value": 1}]}  # a cancellation now costs the first night


def settle(client, reservation, *amounts, status=200):
    rooms = [
        {"reserved_room": room["id"], "amount": amount}
        for room, amount in zip(reservation["rooms"], amounts, strict=False)
    ]
    response = post(client, f"reservations/{reservation['id']}/settlement", {"rooms": rooms})
    assert response.status_code == status, response.json()
    return response.json()


def result(body):
    return (body["kept"], body["to_return"], body["left_to_pay"])


def pay(client, reservation, amount, **extra):
    method = str(PaymentMethod.objects.first().public_id)
    data = {"reservation": reservation["id"], "method": method, "paid_on": day(0), "amount": amount}
    assert post(client, "payments", {**data, **extra}).status_code == 201


def cancel(client, reservation, **data):
    response = post(client, f"reservations/{reservation['id']}/cancel", {"reason": "Отказ", **data})
    assert response.status_code == 200, response.json()
    return response.json()


def refunds(client):
    items = client.get(f"{API}reservations/awaited-payments/").json()
    return [(item["number"], item["amount"]) for item in items if item["kind"] == "refund"]


@pytest.mark.parametrize(
    ("paid", "penalty", "expected"),
    [
        ("200", "100", ("100.00", "100.00", "0.00")),
        ("200", "0", ("0.00", "200.00", "0.00")),  # waived
        ("100", "100", ("100.00", "0.00", "0.00")),
        ("30", "100", ("30.00", "0.00", "70.00")),
        (None, "100", ("0.00", "0.00", "100.00")),
        (None, "0", ("0.00", "0.00", "0.00")),
    ],
)
def test_what_is_kept_and_returned(boss, book, paid, penalty, expected):
    created = book(boss)
    if paid:
        pay(boss, created, paid)
    assert result(settle(boss, created, penalty)) == expected


def test_it_is_what_really_happens(boss, book, plan, parking):
    set_policy(plan, **LATE)
    created = book(boss)
    service = {"reservation": created["id"], "hotel_service": str(parking.public_id), "day": day(0)}
    assert post(boss, "charges", {**service, "quantity": "2"}).status_code == 201
    pay(boss, created, "200")
    body = settle(boss, created, created["rooms"][0]["cancellation_penalty"])
    assert (body["paid"], body["penalty"], body["other"]) == ("200.00", "100.00", "10.00")
    assert result(body) == ("110.00", "90.00", "0.00")
    assert cancel(boss, created)["balance"] == "-90.00"


def test_the_rooms_that_stay_are_still_paid(boss, book):
    created = book(boss, {}, {})
    pay(boss, created, "250")
    assert result(settle(boss, created, "0")) == ("200.00", "50.00", "0.00")
    assert result(settle(boss, created, "0", "0")) == ("0.00", "250.00", "0.00")


def test_only_rooms_of_the_reservation_and_the_own_hotels(boss, book, make_manager, other_hotel):
    first, second = book(boss), book(boss)
    path = f"reservations/{first['id']}/settlement"
    foreign = {"rooms": [{"reserved_room": second["rooms"][0]["id"], "amount": "0"}]}
    assert "rooms" in errors(post(boss, path, foreign))
    codes = ["reservations.view", "reservations.manage"]
    stranger = client_for(make_manager("s@example.com", properties=[other_hotel], codes=codes))
    settle(stranger, first, "0", status=404)


def test_dashboard_reminds_until_the_money_is_returned(boss, book, plan):
    set_policy(plan, **LATE)
    created = book(boss)
    pay(boss, created, "200")
    assert refunds(boss) == []
    cancel(boss, created)
    assert refunds(boss) == [(1, "100.00")]
    pay(boss, created, "40", is_refund=True)
    assert refunds(boss) == [(1, "60.00")]
    pay(boss, created, "60", is_refund=True)
    assert refunds(boss) == []


def test_dashboard_does_not_ask_to_return_what_is_kept(boss, book, plan):
    set_policy(plan, **LATE)
    created = book(boss)
    pay(boss, created, "100")
    cancel(boss, created)
    assert refunds(boss) == []
    # One room is cancelled and the other one still comes: nothing is returned yet.
    group = book(boss, {}, {})
    pay(boss, group, "400")
    post(boss, f"reserved-rooms/{group['rooms'][0]['id']}/cancel", {"penalty": "0", "penalty_reason": "x"})
    assert refunds(boss) == []


def test_refunds_only_of_the_own_hotels(boss, book, make_manager, other_hotel):
    created = book(boss)
    pay(boss, created, "50")
    cancel(boss, created)
    stranger = make_manager("s@example.com", properties=[other_hotel], codes=["reservations.view"])
    assert refunds(boss) == [(1, "50.00")]
    assert refunds(client_for(stranger)) == []
