from decimal import Decimal

import pytest
from django.core import mail
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.booking import services
from apps.booking.models import BookingPage
from apps.conftest import client_for
from apps.nomenclatures.models import MealPlan
from apps.parties.models import Client
from apps.pricing.models import RatePlan
from apps.reservations.models import Reservation, ReservedRoom
from apps.reservations.tests.conftest import book, double, maria, plan, rooms  # noqa: F401
from apps.reservations.tests.helpers import API, code, day, errors, patch, post, price_list, set_policy
from apps.rooms.models import RoomType

pytestmark = pytest.mark.django_db
PAGE = "public/hotels/rila"


@pytest.fixture
def visitor():
    """Nobody is logged in."""
    return APIClient()


@pytest.fixture
def page(boss, hotel, plan):  # noqa: F811
    data = {
        "is_open": True,
        "slug": "Rila",
        "rate_plans": [str(plan.public_id)],
        "notify_email": "desk@example.com",
    }
    response = patch(boss, f"booking-pages/{hotel.public_id}", data)
    assert response.status_code == 200, response.json()
    return BookingPage.objects.get()


def stay(**extra):
    return {"arrival": day(10), "departure": day(12), "adults": 2, **extra}


def wanted(offer, **extra):
    return {
        **stay(),
        "room_type": offer["room_type"],
        "rate_plan": offer["rate_plan"],
        "expected_total": offer["total"],
        "first_name": "Елена",
        "last_name": "Стоянова",
        "email": "elena@example.com",
        "phone": "+359 88 123 4567",
        **extra,
    }


@pytest.fixture
def offer(visitor, page, rooms):  # noqa: F811
    (found,) = post(visitor, f"{PAGE}/offers", stay()).json()
    return found


# --------------------------------------------------------------------------
# What is shown
# --------------------------------------------------------------------------
def test_a_visitor_sees_the_hotel_and_what_is_free(visitor, offer):
    shown = visitor.get(f"{API}{PAGE}/").json()
    assert shown["name"] == "Hotel Rila"
    assert not {"notify_email", "notes", "id"} & set(shown)
    assert (offer["room_type_name"], offer["rate_plan_name"], offer["total"]) == ("Double", "BB", "200.00")
    assert "free" not in offer  # how full the hotel is stays inside


def test_only_the_chosen_plans_are_shown(visitor, offer, hotel, double):  # noqa: F811
    agency = RatePlan.objects.create(
        property=hotel, name="Agency", code="AG", meal_plan=MealPlan.objects.first()
    )
    price_list(agency, double, "50")
    assert [o["rate_plan_name"] for o in post(visitor, f"{PAGE}/offers", stay()).json()] == ["BB"]
    data = wanted(offer, rate_plan=str(agency.public_id), expected_total="100.00")
    assert "rate_plan" in errors(post(visitor, f"{PAGE}/requests", data))


def test_a_closed_page_does_not_exist(visitor, boss, offer, hotel):
    assert patch(boss, f"booking-pages/{hotel.public_id}", {"is_open": False}).status_code == 200
    assert visitor.get(f"{API}{PAGE}/").status_code == 404
    assert post(visitor, f"{PAGE}/offers", stay()).status_code == 404
    assert post(visitor, f"{PAGE}/requests", wanted(offer)).status_code == 404
    assert visitor.get(f"{API}public/hotels/nothing/").status_code == 404
    assert visitor.get(f"{API}reservations/").status_code == 403


# --------------------------------------------------------------------------
# Requests
# --------------------------------------------------------------------------
def test_a_request_waits_for_the_reception(visitor, boss, offer, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        response = post(visitor, f"{PAGE}/requests", wanted(offer, notes="Късно пристигане"))
    assert response.status_code == 201, response.json()
    assert response.json() == {"number": 1, "hold_until": day(2)}
    reservation = Reservation.objects.get()
    assert (reservation.status, reservation.source) == ("inquiry", "website")
    assert (reservation.notes, reservation.created_by) == ("Късно пристигане", None)
    assert reservation.client.display_name == "Елена Стоянова"
    assert reservation.client.phone == "+359 88 123 4567"
    assert ReservedRoom.objects.get().price == Decimal("200.00")

    to_guest, to_hotel = mail.outbox
    assert (to_guest.to, to_hotel.to) == (["elena@example.com"], ["desk@example.com"])
    assert "200.00 EUR" in to_guest.body and "не е потвърдена" in to_guest.body
    for message in mail.outbox:
        text = message.subject + message.body
        assert "Късно" not in text and "Елена" not in text

    with django_capture_on_commit_callbacks(execute=True):
        assert post(boss, f"reservations/{reservation.public_id}/confirm").status_code == 200
    assert "Потвърдена" in mail.outbox[2].subject and mail.outbox[2].to == ["elena@example.com"]


def test_the_guest_is_told_the_conditions(
    boss,
    visitor,
    offer,
    plan,  # noqa: F811
    django_capture_on_commit_callbacks,
):
    set_policy(
        plan,
        prepay_kind="nights",
        prepay_value=1,
        prepay_days_before=7,
        release_unpaid=True,
        steps=[{"days": 7, "kind": "nights", "value": 1}],
    )
    with django_capture_on_commit_callbacks(execute=True):
        post(visitor, f"{PAGE}/requests", wanted(offer))
    reservation = Reservation.objects.get()
    with django_capture_on_commit_callbacks(execute=True):
        assert post(boss, f"reservations/{reservation.public_id}/confirm").status_code == 200
    received, _to_hotel, confirmed = (message.body for message in mail.outbox)
    due = ".".join(reversed(day(3).split("-")))
    for body in (received, confirmed):
        assert f"Платете 100 € до {due}, иначе резервацията изгаря." in body
        assert f"Безплатен отказ до {due}." in body
    assert "начините да платите" in confirmed and "начините да платите" not in received
    assert "Без предплащане" not in confirmed


def test_who_pays_at_the_hotel_is_not_asked_to_pay_in_advance(
    boss, visitor, offer, django_capture_on_commit_callbacks
):
    post(visitor, f"{PAGE}/requests", wanted(offer))
    with django_capture_on_commit_callbacks(execute=True):
        post(boss, f"reservations/{Reservation.objects.get().public_id}/confirm")
    (confirmed,) = mail.outbox
    assert "Без предплащане: плаща се на място." in confirmed.body
    assert "начините да платите" not in confirmed.body


def test_the_guest_is_answered_in_the_chosen_language(visitor, offer, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        visitor.post(f"{API}{PAGE}/requests/", wanted(offer), format="json", HTTP_ACCEPT_LANGUAGE="en")
    to_guest, to_hotel = mail.outbox
    assert "Payment and cancellation:" in to_guest.body and "Free cancellation" in to_guest.body
    assert to_guest.subject.startswith("Request No. 1") and "заявка" in to_hotel.subject
    assert Client.objects.get().language == "en"


def test_reservations_of_the_staff_send_nothing(boss, book, django_capture_on_commit_callbacks):  # noqa: F811
    created = book(boss, source="website", confirmed=False, hold_until=day(1))
    with django_capture_on_commit_callbacks(execute=True):
        assert post(boss, f"reservations/{created['id']}/confirm").status_code == 200
    assert mail.outbox == []


def test_a_broken_mail_server_does_not_spoil_the_request(
    visitor, offer, settings, django_capture_on_commit_callbacks
):
    settings.EMAIL_BACKEND = "apps.booking.tests.test_booking.BrokenBackend"
    with django_capture_on_commit_callbacks(execute=True):
        assert post(visitor, f"{PAGE}/requests", wanted(offer)).status_code == 201


class BrokenBackend:
    def __init__(self, *args, **kwargs):
        pass

    def send_messages(self, messages):
        raise ConnectionRefusedError


def test_sold_rooms_disappear(visitor, offer):
    for number in range(2):
        data = wanted(offer, email=f"guest{number}@example.com")
        assert post(visitor, f"{PAGE}/requests", data).status_code == 201
    assert post(visitor, f"{PAGE}/offers", stay()).json() == []
    assert "room_type" in errors(post(visitor, f"{PAGE}/requests", wanted(offer)))
    assert Reservation.objects.count() == 2


def test_a_changed_price_is_not_agreed_silently(visitor, offer, plan, double):  # noqa: F811
    price_list(plan, double, "130")
    response = post(visitor, f"{PAGE}/requests", wanted(offer))
    assert (response.status_code, code(response)) == (409, "price_changed")
    assert not Reservation.objects.exists() and not Client.objects.exists()


def test_a_known_client_is_recognised_but_not_changed(visitor, offer, maria):  # noqa: F811
    same = {"first_name": "Мария", "last_name": "Иванова", "email": "M@example.com"}
    response = post(visitor, f"{PAGE}/requests", wanted(offer, **same))
    assert set(response.json()) == {"number", "hold_until"}
    reservation = Reservation.objects.get()
    maria.refresh_from_db()
    assert reservation.client == maria and maria.phone == ""
    assert "+359 88 123 4567" in reservation.notes


# --------------------------------------------------------------------------
# Abuse
# --------------------------------------------------------------------------
def test_one_person_cannot_block_the_hotel(visitor, offer, monkeypatch):
    monkeypatch.setattr(services, "MAX_WAITING_PER_GUEST", 1)
    assert post(visitor, f"{PAGE}/requests", wanted(offer)).status_code == 201
    assert code(post(visitor, f"{PAGE}/requests", wanted(offer))) == "too_many_requests"
    other = wanted(offer, email="other@example.com")
    monkeypatch.setattr(services, "MAX_WAITING", 1)
    assert code(post(visitor, f"{PAGE}/requests", other)) == "too_many_requests"
    # An expired inquiry no longer counts and no longer keeps the room.
    Reservation.objects.update(hold_until=day(-1))
    assert post(visitor, f"{PAGE}/requests", other).status_code == 201


def test_requests_from_one_address_are_limited(visitor, offer, monkeypatch):
    rates = {"booking_search": "60/min", "booking_request": "1/hour"}
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", rates)
    assert post(visitor, f"{PAGE}/requests", wanted(offer)).status_code == 201
    assert post(visitor, f"{PAGE}/requests", wanted(offer)).status_code == 429
    assert post(visitor, f"{PAGE}/offers", stay()).status_code == 200


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("arrival", -1),
        ("arrival", 600),
        ("departure", 60),
        ("adults", 0),
        ("children_ages", [18]),
        ("email", "not an address"),
        ("phone", "call me"),
        ("first_name", ""),
        ("notes", "x" * 1001),
        ("website", "http://spam.example"),
    ],
)
def test_wrong_data_is_refused(visitor, offer, field, value):
    if field in ("arrival", "departure"):
        value = day(value)
    extra = {"departure": day(601)} if value == day(600) else {}
    response = post(visitor, f"{PAGE}/requests", wanted(offer, **{**extra, field: value}))
    assert field in errors(response)
    assert not Reservation.objects.exists()


def test_a_room_of_another_hotel_is_refused(visitor, offer, other_hotel):
    foreign = RoomType.objects.create(
        property=other_hotel, name="Suite", code="S", standard_occupancy=2, max_adults=2, max_occupancy=2
    )
    data = wanted(offer, room_type=str(foreign.public_id))
    assert "room_type" in errors(post(visitor, f"{PAGE}/requests", data))


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
def test_settings(boss, hotel, other_hotel, plan, page, make_manager):  # noqa: F811
    url = f"booking-pages/{hotel.public_id}"
    shown = boss.get(f"{API}{url}/").json()
    assert shown["page"]["slug"] == "rila"
    assert shown["plans"] == [{"id": str(plan.public_id), "name": "BB"}]
    assert "rate_plans" in errors(patch(boss, url, {"rate_plans": []}))
    assert "privacy_url" in errors(patch(boss, url, {"privacy_url": "javascript:alert(1)"}))
    assert "slug" in errors(patch(boss, url, {"slug": "две думи"}))
    assert patch(boss, url, {"hold_days": 3}).json()["page"]["rate_plans"] == [str(plan.public_id)]
    other = f"booking-pages/{other_hotel.public_id}"
    assert "slug" in errors(patch(boss, other, {"slug": "RILA"}))
    wrong = {"slug": "pirin", "rate_plans": [str(plan.public_id)]}
    assert "rate_plans" in errors(patch(boss, other, wrong))

    viewer = client_for(make_manager("v@example.com", properties=[hotel], codes=["properties.view"]))
    assert viewer.get(f"{API}{url}/").status_code == 200
    assert patch(viewer, url, {"is_open": False}).status_code == 403
    assert viewer.get(f"{API}{other}/").status_code == 404
