"""The account of a reservation: what the payments cover."""

import pytest

from apps.conftest import client_for
from apps.nomenclatures.models import PaymentMethod

from .helpers import API, code, day, post, set_policy

pytestmark = pytest.mark.django_db
# Arrival in 10 days; two nights of 100 € for each room.


def folio(client, reservation):
    response = client.get(f"{API}reservations/{reservation['id']}/folio/")
    assert response.status_code == 200, response.json()
    return response.json()


def pay(client, reservation, amount, **extra):
    method = str(PaymentMethod.objects.first().public_id)
    data = {"reservation": reservation["id"], "method": method, "paid_on": day(0), "amount": amount}
    response = post(client, "payments", {**data, **extra})
    assert response.status_code == 201, response.json()


def nights(body):
    return [(line["day"], line["paid"], line["state"]) for line in body["nights"]]


def next_nights(body):
    return [(item["nights"], item["until"], item["amount"]) for item in body["next_nights"]]


def test_payments_cover_the_nights_in_order(boss, book):
    created = book(boss)
    body = folio(boss, created)
    assert nights(body) == [(day(10), "0.00", "unpaid"), (day(11), "0.00", "unpaid")]
    assert next_nights(body) == [(1, day(10), "100.00"), (2, day(11), "200.00")]

    pay(boss, created, "130")
    body = folio(boss, created)
    assert nights(body) == [(day(10), "100.00", "paid"), (day(11), "30.00", "partial")]
    assert next_nights(body) == [(1, day(11), "70.00")]
    assert (body["total"], body["paid"], body["balance"]) == ("200.00", "130.00", "70.00")

    pay(boss, created, "70")
    body = folio(boss, created)
    assert [line["state"] for line in body["nights"]] == ["paid", "paid"]
    assert (body["next_nights"], body["balance"]) == ([], "0.00")


def test_returned_money_uncovers_the_last_nights(boss, book):
    created = book(boss)
    pay(boss, created, "200")
    pay(boss, created, "150", is_refund=True)
    assert nights(folio(boss, created)) == [(day(10), "50.00", "partial"), (day(11), "0.00", "unpaid")]


def test_rooms_of_a_group_are_paid_day_by_day(boss, book):
    created = book(boss, {}, {"arrival": day(11), "departure": day(13)})
    pay(boss, created, "250")
    body = folio(boss, created)
    assert nights(body) == [
        (day(10), "100.00", "paid"),
        (day(11), "100.00", "paid"),
        (day(11), "50.00", "partial"),
        (day(12), "0.00", "unpaid"),
    ]
    assert next_nights(body) == [(1, day(11), "50.00"), (2, day(12), "150.00")]


def test_rest_of_the_deposit_is_proposed(boss, book, plan):
    set_policy(plan, prepay_kind="percent", prepay_value=60, prepay_days_before=7)
    created = book(boss)
    assert folio(boss, created)["deposit"] == "120.00"
    pay(boss, created, "50")
    assert folio(boss, created)["deposit"] == "70.00"
    pay(boss, created, "70")
    assert folio(boss, created)["deposit"] is None


def test_cancelled_reservation_owes_only_the_penalty(boss, book, plan):
    set_policy(plan, prepay_kind="whole", prepay_days_before=7, is_refundable=False, steps=[])
    created = book(boss)
    assert post(boss, f"reservations/{created['id']}/cancel", {"reason": "Отказ"}).status_code == 200
    pay(boss, created, "50")
    body = folio(boss, created)
    assert (body["nights"], body["next_nights"], body["deposit"]) == ([], [], None)
    (penalty,) = body["charges"]
    assert (penalty["amount"], penalty["paid"], penalty["state"]) == ("200.00", "50.00", "partial")


def test_nights_go_before_the_services(boss, book, parking):
    created = book(boss)
    service = {"reservation": created["id"], "hotel_service": str(parking.public_id), "day": day(0)}
    assert post(boss, "charges", {**service, "quantity": "8"}).status_code == 201
    pay(boss, created, "210")
    body = folio(boss, created)
    assert [line["state"] for line in body["nights"]] == ["paid", "paid"]
    (line,) = body["charges"]
    assert (line["description"], line["paid"], line["state"]) == ("Паркинг", "10.00", "partial")
    pay(boss, created, "50")
    body = folio(boss, created)
    assert (body["charges"][0]["state"], body["balance"]) == ("paid", "-20.00")  # overpaid


def test_free_stay_needs_no_payment(boss, book):
    body = folio(boss, book(boss, {"manual_price": "0", "manual_price_reason": "Подарък"}))
    assert [line["state"] for line in body["nights"]] == ["paid", "paid"]
    assert (body["next_nights"], body["deposit"]) == ([], None)


def test_account_is_only_for_the_own_hotels(boss, book, make_manager, other_hotel, hotel):
    created = book(boss)
    path = f"{API}reservations/{created['id']}/folio/"
    stranger = make_manager("s@example.com", properties=[other_hotel], codes=["reservations.view"])
    assert client_for(stranger).get(path).status_code == 404
    clerk = make_manager("c@example.com", properties=[hotel], codes=["guests.view"])
    response = client_for(clerk).get(path)
    assert (response.status_code, code(response)) == (403, "permission_denied")


def test_account_makes_no_query_per_night(boss, book, django_assert_max_num_queries):
    created = book(boss, {"departure": day(40)}, {"departure": day(40)})
    with django_assert_max_num_queries(20):
        folio(boss, created)
