"""The terms and the deposit of a reservation."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.conftest import client_for
from apps.nomenclatures.models import PaymentMethod
from apps.pricing.services import create_ready_policies, save_policy
from apps.reservations.models import Reservation

from .helpers import API, code, day, errors, patch, post, set_policy

pytestmark = pytest.mark.django_db
# Arrival in 10 days, two nights of 100 €.
WEEK_BEFORE = {"prepay_kind": "nights", "prepay_value": 1, "prepay_days_before": 7}


@pytest.fixture
def standard(plan):
    return set_policy(plan, "Стандартна", **WEEK_BEFORE, steps=[{"days": 7, "kind": "nights", "value": 1}])


@pytest.fixture
def lenient(standard, hotel):
    """Another policy of the hotel, not used by the plan."""
    create_ready_policies_without(hotel, "Стандартна")
    return hotel.payment_policies.get(name="Плащане на място")


def create_ready_policies_without(hotel, name):
    policy = hotel.payment_policies.get(name=name)
    policy.name = "Временно"
    save_policy(policy)
    create_ready_policies(hotel)


@pytest.fixture
def clerk(make_manager, hotel):
    codes = ["reservations.view", "reservations.manage"]
    return client_for(make_manager("clerk@example.com", properties=[hotel], codes=codes))


def deposit(body):
    return (body["deposit_amount"], body["deposit_due"])


def read(client, reservation):
    return client.get(f"{API}reservations/{reservation['id']}/").json()


def written(day_iso):
    year, month, number = day_iso.split("-")
    return f"{number}.{month}.{year}"


# --------------------------------------------------------------------------
# Terms
# --------------------------------------------------------------------------
def test_reservation_takes_the_policy_by_itself(boss, book, standard):
    created = book(boss)
    (room,) = created["rooms"]
    assert (room["policy"], room["policy_reason"]) == (str(standard.public_id), "")
    assert room["conditions"][0] == f"Безплатен отказ до {written(day(3))}."
    assert deposit(created) == ("100.00", day(3))
    assert created["deposit_text"] == f"Платете 100 € до {written(day(3))}."


def test_changed_policy_is_only_for_new_reservations(boss, book, standard):
    old = book(boss)
    standard.prepay_value, standard.is_refundable = 2, False
    save_policy(standard)
    room = f"reserved-rooms/{old['rooms'][0]['id']}"
    assert patch(boss, room, {"adults": 1}).status_code == 200  # any other change keeps them too
    old = read(boss, old)
    assert old["rooms"][0]["cancellation_penalty"] == "0.00"
    assert deposit(old) == ("100.00", day(3))
    new = book(boss)
    assert new["rooms"][0]["cancellation_penalty"] == "200.00"
    assert deposit(new) == ("200.00", day(3))


def test_another_policy_needs_a_right_and_a_reason(boss, clerk, book, standard, lenient):
    created = book(clerk)
    room = f"reserved-rooms/{created['rooms'][0]['id']}"
    choice = {"policy": str(lenient.public_id)}
    assert patch(clerk, room, {**choice, "policy_reason": "Редовен"}).status_code == 403
    assert "policy_reason" in errors(patch(boss, room, choice))
    changed = patch(boss, room, {**choice, "policy_reason": "Редовен"}).json()
    assert (changed["policy_name"], changed["policy_reason"]) == ("Плащане на място", "Редовен")
    assert deposit(read(boss, created)) == ("0.00", None)
    # Somebody without the right can still change the rest.
    kept = patch(clerk, room, {**choice, "policy_reason": "", "adults": 1}).json()
    assert (kept["policy_name"], kept["policy_reason"]) == ("Плащане на място", "Редовен")
    back = patch(boss, room, {"policy": None}).json()
    assert (back["policy"], back["policy_reason"]) == (str(standard.public_id), "")
    assert deposit(read(boss, created)) == ("100.00", day(3))


def test_another_policy_when_booking(boss, clerk, book, lenient):
    choice = {"policy": str(lenient.public_id), "policy_reason": "Редовен"}
    book(clerk, choice, status=403)
    assert not Reservation.objects.exists()
    assert book(boss, choice)["rooms"][0]["policy_reason"] == "Редовен"
    assert "policy_reason" in book(boss, {**choice, "policy_reason": ""}, status=400)["error"]["details"]


def test_policy_of_another_hotel_is_refused(boss, book, standard, other_hotel):
    create_ready_policies(other_hotel)
    foreign = other_hotel.payment_policies.first()
    book(boss, {"policy": str(foreign.public_id), "policy_reason": "x"}, status=400)


def test_policy_does_not_change_after_the_check_in(boss, book, standard, lenient, rooms):
    created = book(boss, {"arrival": day(0), "departure": day(2), "room": str(rooms[0].public_id)})
    Reservation.objects.get().rooms.update(status="checked_in")
    room = f"reserved-rooms/{created['rooms'][0]['id']}"
    response = patch(boss, room, {"policy": str(lenient.public_id), "policy_reason": "x"})
    assert code(response) == "already_checked_in"


# --------------------------------------------------------------------------
# Deposit
# --------------------------------------------------------------------------
def test_paid_deposit_is_not_asked_for_again(boss, book, standard):
    created = book(boss)
    payment = {
        "reservation": created["id"],
        "method": str(PaymentMethod.objects.first().public_id),
        "paid_on": day(0),
    }
    assert post(boss, "payments", {**payment, "amount": "60"}).status_code == 201
    assert read(boss, created)["deposit_text"].startswith("Платете 100 €")
    assert post(boss, "payments", {**payment, "amount": "40"}).status_code == 201
    assert read(boss, created)["deposit_text"] == "Предплащането от 100 € е платено."


def test_guest_for_tomorrow_pays_on_arrival(boss, book, standard):
    created = book(boss, {"arrival": day(1), "departure": day(3)})
    assert deposit(created) == ("100.00", day(1))
    assert created["deposit_text"] == "Платете 100 € при настаняването."


def test_deposit_follows_the_rooms(boss, book, standard):
    created = book(boss, {}, {"arrival": day(9), "departure": day(10)})
    assert deposit(created) == ("200.00", day(2))
    second = next(room["id"] for room in created["rooms"] if room["arrival"] == day(9))
    assert post(boss, f"reserved-rooms/{second}/cancel", {"reason": ""}).status_code == 200
    assert deposit(read(boss, created)) == ("100.00", day(3))
    assert post(boss, f"reserved-rooms/{second}/reopen").status_code == 200
    assert deposit(read(boss, created)) == ("200.00", day(2))
    # A cancelled reservation keeps what was asked for.
    post(boss, f"reservations/{created['id']}/cancel", {"reason": ""})
    assert deposit(read(boss, created)) == ("200.00", day(2))


def test_inquiry_is_asked_for_a_deposit_when_confirmed(boss, book, plan):
    set_policy(plan, prepay_kind="percent", prepay_value=50, prepay_days_after=2)
    created = book(boss, confirmed=False, hold_until=day(3))
    assert (*deposit(created), created["deposit_text"]) == ("0.00", None, "")
    assert created["rooms"][0]["conditions"][0].startswith("Платете 100 € до")
    Reservation.objects.update(created_at=timezone.now() - timedelta(days=5))
    confirmed = post(boss, f"reservations/{created['id']}/confirm").json()
    assert deposit(confirmed) == ("100.00", day(2))


def test_another_deposit_needs_a_right_and_a_reason(boss, clerk, book, standard):
    other = {"deposit_manual": True, "deposit_amount": "30", "deposit_due": day(5)}
    assert "deposit_reason" in book(boss, **other, status=400)["error"]["details"]
    book(clerk, **other, deposit_reason="Редовен", status=403)
    created = book(boss, **other, deposit_reason="Редовен")
    assert deposit(created) == ("30.00", day(5))
    url = f"reservations/{created['id']}"
    # It stays when the rooms change, and others may change the rest of the reservation.
    patch(boss, f"reserved-rooms/{created['rooms'][0]['id']}", {"departure": day(13)})
    assert patch(clerk, url, {"notes": "x"}).status_code == 200
    assert deposit(read(boss, created)) == ("30.00", day(5))
    assert patch(clerk, url, {"deposit_amount": "10"}).status_code == 403
    back = patch(clerk, url, {"deposit_manual": False}).json()
    assert (*deposit(back), back["deposit_reason"]) == ("100.00", day(3), "")


def test_deposit_without_a_policy_that_asks_for_it_is_free_to_agree(clerk, book):
    created = book(clerk, deposit_manual=True, deposit_amount="50", deposit_due=day(3), deposit_reason="x")
    assert (*deposit(created), created["deposit_reason"]) == ("50.00", day(3), "")
    assert deposit(book(clerk, deposit_amount="50")) == ("0.00", None)


def test_offers_tell_the_conditions(boss, hotel, standard, rooms):
    stay = {"property": str(hotel.public_id), "arrival": day(10), "departure": day(12), "adults": 2}
    (offer,) = post(boss, "room-offers", stay).json()
    assert offer["conditions"][:2] == [
        f"Платете 100 € до {written(day(3))}.",
        f"Безплатен отказ до {written(day(3))}.",
    ]
