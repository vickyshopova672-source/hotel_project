"""A prepayment that is not paid in time: the reservation is given up and its rooms are free again."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.conftest import client_for
from apps.nomenclatures.models import PaymentMethod
from apps.reservations.models import Reservation, ReservedRoom

from .helpers import API, code, day, errors, free, patch, post, set_policy

pytestmark = pytest.mark.django_db
# Arrival in 10 days, two nights of 100 €, two rooms in the hotel. The first night is due 7 days before.
RELEASING = {
    "prepay_kind": "nights",
    "prepay_value": 1,
    "prepay_days_before": 7,
    "release_unpaid": True,
    "steps": [{"days": 7, "kind": "nights", "value": 1}],
}


@pytest.fixture
def releasing(plan):
    return set_policy(plan, "Изгаряща", **RELEASING)


@pytest.fixture
def later(monkeypatch):
    """Moves today that many days ahead. ``day()`` moves with it."""
    today = timezone.localdate()

    def _later(days):
        monkeypatch.setattr(timezone, "localdate", lambda *args, **kw: today + timedelta(days=days))

    return _later


def read(client, reservation):
    return client.get(f"{API}reservations/{reservation['id']}/").json()


def pay(client, reservation, amount, status=201, **extra):
    data = {
        "reservation": reservation["id"],
        "method": str(PaymentMethod.objects.first().public_id),
        "paid_on": day(0),
        "amount": amount,
        **extra,
    }
    response = post(client, "payments", data)
    assert response.status_code == status, response.json()
    return response.json()


def take_back(client, reservation):
    return post(client, f"reservations/{reservation['id']}/take-back")


def awaited(client):
    items = client.get(f"{API}reservations/awaited-payments/").json()
    return [(item["number"], item["kind"], item["amount"], item["is_late"]) for item in items]


# --------------------------------------------------------------------------
# Giving up
# --------------------------------------------------------------------------
def test_room_is_kept_until_the_end_of_the_last_day(boss, book, hotel, releasing, later):
    created = book(boss)
    assert (created["hold_until"], created["is_expired"]) == (day(3), False)
    assert created["deposit_text"].endswith("иначе резервацията изгаря.")
    later(3)
    assert free(boss, hotel, 7, 9) == 1
    later(4)
    assert free(boss, hotel, 6, 8) == 2
    body = read(boss, created)
    assert (body["status"], body["is_expired"]) == ("confirmed", True)
    assert body["deposit_text"].startswith("Не са платени 100 €")
    assert body["rooms"][0]["cancellation_penalty"] == "0.00"


def test_only_reminds_when_the_policy_says_so(boss, book, hotel, plan, later):
    set_policy(plan, "Напомняща", **{**RELEASING, "release_unpaid": False})
    created = book(boss)
    assert (created["hold_until"], "изгаря" in created["deposit_text"]) == (None, False)
    later(4)
    assert free(boss, hotel, 6, 8) == 1
    assert read(boss, created)["deposit_text"].startswith("Срокът за плащане на 100 € мина на")


def test_guest_for_tomorrow_is_never_given_up(boss, book, hotel, releasing, later):
    created = book(boss, {"arrival": day(1), "departure": day(3)})
    assert created["hold_until"] is None
    later(1)
    assert read(boss, created)["is_expired"] is False


@pytest.mark.parametrize("amount", ["20", "100"])
def test_any_payment_stops_it(boss, book, hotel, releasing, later, amount):
    created = book(boss)
    paid = pay(boss, created, amount)
    assert read(boss, created)["hold_until"] is None
    later(4)
    assert free(boss, hotel, 6, 8) == 1
    # Taken back after the term: it is not given up at once, a person decides.
    assert boss.delete(f"{API}payments/{paid['id']}/").status_code == 204
    assert read(boss, created)["is_expired"] is False


def test_payment_that_is_deleted_in_time_starts_the_term_again(boss, book, releasing):
    created = book(boss)
    paid = pay(boss, created, "100")
    boss.delete(f"{API}payments/{paid['id']}/")
    assert read(boss, created)["hold_until"] == day(3)
    post(boss, f"payments/{paid['id']}/restore")
    assert read(boss, created)["hold_until"] is None


def test_given_up_only_if_every_room_would_be(boss, book, releasing, hotel):
    from apps.pricing.services import create_ready_policies

    create_ready_policies(hotel)
    here = hotel.payment_policies.get(name="Плащане на място")
    created = book(boss, {}, {"policy": str(here.public_id), "policy_reason": "Редовен"})
    assert (created["deposit_due"], created["hold_until"]) == (day(3), None)


def test_inquiry_gets_the_term_when_confirmed(boss, book, releasing):
    created = book(boss, confirmed=False, hold_until=day(1))
    assert post(boss, f"reservations/{created['id']}/confirm").json()["hold_until"] == day(3)


def test_early_guest_is_not_given_up(boss, book, hotel, releasing, rooms, later):
    created = book(boss, {"room": str(rooms[0].public_id)})
    room = created["rooms"][0]["id"]
    guest = {"reserved_room": room, "first_name": "Иван", "last_name": "Петров", "birth_date": "1980-01-01"}
    guest |= {"sex": "M", "citizenship": "DE"}
    assert post(boss, "guests", guest).status_code == 201
    response = post(boss, f"reserved-rooms/{room}/check-in", {"from_today": True})
    assert response.status_code == 200, response.json()
    assert read(boss, created)["hold_until"] is None
    assert post(boss, f"reserved-rooms/{room}/undo-check-in").status_code == 200
    later(4)
    assert read(boss, created)["is_expired"] is False


def test_room_added_after_the_term_does_not_give_up_the_reservation(boss, book, releasing, plan, double):
    created = book(boss)
    Reservation.objects.update(confirmed_on=timezone.localdate() - timedelta(days=9))
    set_policy(plan, "Бърза", **{**RELEASING, "prepay_days_after": 2})
    room = {
        "reservation": created["id"],
        "room_type": str(double.public_id),
        "rate_plan": str(plan.public_id),
        "arrival": day(10),
        "departure": day(12),
        "adults": 2,
    }
    assert post(boss, "reserved-rooms", room).status_code == 201
    assert read(boss, created)["is_expired"] is False


# --------------------------------------------------------------------------
# After it was given up
# --------------------------------------------------------------------------
@pytest.fixture
def lapsed(boss, book, releasing, rooms, later):
    created = book(boss)
    later(4)
    return created


def test_taken_back_if_there_is_a_room(boss, hotel, lapsed, later):
    response = take_back(boss, lapsed)
    assert (response.status_code, response.json()["is_expired"]) == (200, False)
    assert free(boss, hotel, 6, 8) == 1
    assert code(take_back(boss, lapsed)) == "not_released"
    later(5)
    assert read(boss, lapsed)["is_expired"] is False


def test_not_taken_back_when_the_rooms_are_sold(boss, book, lapsed):
    book(boss, *[{"arrival": day(6), "departure": day(8)}] * 2)
    assert "room_type" in errors(take_back(boss, lapsed))
    assert read(boss, lapsed)["is_expired"] is True


def test_late_payment_takes_the_rooms_again(boss, hotel, lapsed):
    pay(boss, lapsed, "100")
    assert read(boss, lapsed)["is_expired"] is False
    assert free(boss, hotel, 6, 8) == 1


def test_late_payment_is_recorded_even_if_the_rooms_are_sold(boss, book, hotel, lapsed):
    book(boss, *[{"arrival": day(6), "departure": day(8)}] * 2)
    pay(boss, lapsed, "100")
    body = read(boss, lapsed)
    assert (body["paid"], body["is_expired"]) == ("100.00", True)
    assert (body["number"], "released", "0.00", True) in awaited(boss)
    assert free(boss, hotel, 6, 8) == 0


def test_another_term_takes_the_rooms_again(boss, hotel, lapsed):
    other = {
        "deposit_manual": True,
        "deposit_amount": "100",
        "deposit_due": day(2),
        "deposit_reason": "Обади се",
    }
    body = patch(boss, f"reservations/{lapsed['id']}", {**other, "release_unpaid": True}).json()
    assert (body["hold_until"], body["is_expired"]) == (day(2), False)
    assert free(boss, hotel, 6, 8) == 1


def test_other_changes_do_not_take_it_back(boss, hotel, lapsed):
    assert patch(boss, f"reservations/{lapsed['id']}", {"notes": "x"}).status_code == 200
    room = f"reserved-rooms/{lapsed['rooms'][0]['id']}"
    assert patch(boss, room, {"arrival": day(20), "departure": day(22)}).status_code == 200
    assert read(boss, lapsed)["is_expired"] is True
    # Now the term is ahead again.
    assert take_back(boss, lapsed).json()["hold_until"] == day(13)


def test_what_is_refused_until_it_is_taken_back(boss, lapsed, double, plan):
    room = lapsed["rooms"][0]["id"]
    assert code(post(boss, f"reserved-rooms/{room}/check-in", {})) == "reservation_released"
    new = {
        "reservation": lapsed["id"],
        "room_type": str(double.public_id),
        "rate_plan": str(plan.public_id),
        "arrival": day(6),
        "departure": day(8),
        "adults": 2,
    }
    assert code(post(boss, "reserved-rooms", new)) == "reservation_released"


def test_cancelled_without_a_penalty(boss, lapsed):
    body = post(boss, f"reservations/{lapsed['id']}/cancel", {"reason": ""}).json()
    assert (body["status"], body["charged"], body["is_expired"]) == ("cancelled", "0.00", False)


def test_not_in_the_reports(boss, hotel, lapsed, later):
    from apps.reports.operations import sold_nights
    from apps.reports.table import Query

    query = Query(hotel=hotel, start=timezone.localdate(), end=timezone.localdate() + timedelta(days=30))
    assert ReservedRoom.objects.get().nights.count() == 2
    assert sold_nights(query).count() == 0
    take_back(boss, lapsed)
    assert sold_nights(query).count() == 2


# --------------------------------------------------------------------------
# Agreed with one client
# --------------------------------------------------------------------------
def test_no_giving_up_for_one_client(boss, book, releasing, make_manager, hotel):
    created = book(boss)
    path = f"reservations/{created['id']}"
    same = {"deposit_manual": True, "deposit_amount": "100", "deposit_due": day(3), "release_unpaid": False}
    assert "deposit_reason" in errors(patch(boss, path, same))
    clerk = client_for(
        make_manager("c@example.com", properties=[hotel], codes=["reservations.view", "reservations.manage"])
    )
    assert patch(clerk, path, {**same, "deposit_reason": "Редовен"}).status_code == 403
    body = patch(boss, path, {**same, "deposit_reason": "Редовен"}).json()
    assert (body["hold_until"], body["release_unpaid"]) == (None, False)
    back = patch(boss, path, {"deposit_manual": False}).json()
    assert (back["hold_until"], back["release_unpaid"]) == (day(3), True)


# --------------------------------------------------------------------------
# The rest, and the dashboard
# --------------------------------------------------------------------------
def test_rest_is_only_reminded_of(boss, book, hotel, plan, later):
    set_policy(plan, **{**RELEASING, "rest_days_before": 2})
    created = book(boss)
    assert created["deposit_text"].endswith(f"Платете остатъка до {'.'.join(reversed(day(8).split('-')))}.")
    pay(boss, created, "100")
    assert awaited(boss) == [(1, "rest", "100.00", False)]
    later(9)
    assert awaited(boss) == [(1, "rest", "100.00", True)]
    assert free(boss, hotel, 1, 3) == 1
    pay(boss, created, "100")
    assert awaited(boss) == []


def test_dashboard_lists_what_needs_attention(boss, book, plan, releasing, later):
    book(boss)
    set_policy(plan, "Напомняща", **{**RELEASING, "release_unpaid": False})
    partly = book(boss, {"arrival": day(12), "departure": day(14)})
    pay(boss, partly, "30")
    book(boss, {"arrival": day(1), "departure": day(2)})  # pays on arrival
    book(boss, {"arrival": day(40), "departure": day(42)})  # too far
    assert awaited(boss) == [(1, "releases", "100.00", False), (2, "deposit", "70.00", False)]
    later(6)
    assert awaited(boss) == [(1, "released", "100.00", True), (2, "deposit", "70.00", True)]


def test_dashboard_shows_who_pays_on_arrival_on_that_day(boss, book, rooms, later):
    created = book(boss, {"arrival": day(1), "departure": day(3), "room": str(rooms[0].public_id)})
    assert awaited(boss) == []
    later(1)
    assert awaited(boss) == [(1, "arrival", "200.00", False)]
    later(2)
    assert awaited(boss) == [(1, "arrival", "200.00", True)]  # neither came nor was marked as a no-show
    pay(boss, created, "200")
    assert awaited(boss) == []


def test_dashboard_shows_guests_in_the_hotel_until_all_is_paid(boss, book, rooms, later):
    created = book(boss, {"arrival": day(0), "departure": day(2), "room": str(rooms[0].public_id)})
    assert awaited(boss) == [(1, "arrival", "200.00", False)]
    ReservedRoom.objects.update(status="checked_in")
    pay(boss, created, "150")
    assert awaited(boss) == [(1, "in_house", "50.00", False)]
    later(3)
    assert awaited(boss) == [(1, "in_house", "50.00", True)]
    pay(boss, created, "50")
    assert awaited(boss) == []


def test_dashboard_shows_only_the_own_hotels(boss, book, releasing, make_manager, other_hotel):
    book(boss)
    stranger = make_manager("s@example.com", properties=[other_hotel], codes=["reservations.view"])
    assert awaited(client_for(stranger)) == []
    nobody = make_manager("n@example.com", properties=[other_hotel], codes=["guests.view"])
    assert client_for(nobody).get(f"{API}reservations/awaited-payments/").status_code == 403


def test_dashboard_makes_no_query_per_reservation(boss, book, releasing, django_assert_max_num_queries):
    for start in (10, 13, 16):
        book(boss, {"arrival": day(start), "departure": day(start + 2)})
    with django_assert_max_num_queries(12):
        assert len(awaited(boss)) == 3
