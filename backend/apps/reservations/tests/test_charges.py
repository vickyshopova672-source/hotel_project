"""Services and penalties of a reservation."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.catalog.models import HotelService, Service, ServiceCategory, ServicePrice
from apps.conftest import client_for
from apps.nomenclatures.models import AgeGroup, VatCategory
from apps.organizations.models import Outlet
from apps.reservations.models import Charge, ReservedRoom

from .helpers import API, TWO_WEEKS, D, code, day, errors, patch, post, set_policy

pytestmark = pytest.mark.django_db


@pytest.fixture
def parking(hotel, alpha):
    """5 € a day, 2 € for children, from the hotel company."""
    service = Service.objects.create(
        name="Паркинг",
        translations={"en": "Parking"},
        unit="day",
        category=ServiceCategory.objects.first(),
        vat_category=VatCategory.objects.get(name="Стандартна ставка"),
    )
    outlet = Outlet.objects.create(property=hotel, company=alpha, name="Рецепция", outlet_type="other")
    offer = HotelService.objects.create(service=service, outlet=outlet)
    since = timezone.localdate() - timedelta(days=30)
    ServicePrice.objects.create(hotel_service=offer, price=5, valid_from=since)
    ServicePrice.objects.create(
        hotel_service=offer, price=2, valid_from=since, age_group=AgeGroup.objects.get(name="Дете")
    )
    return offer


def add(client, reservation, offer, status=201, **extra):
    data = {
        "reservation": reservation["id"],
        "hotel_service": str(offer.public_id),
        "day": day(10),
        "quantity": "2",
        **extra,
    }
    response = post(client, "charges", data)
    assert response.status_code == status, response.json()
    return response.json()


def reservation_of(client, reservation):
    return client.get(f"{API}reservations/{reservation['id']}/").json()


def room_of(reservation):
    return ReservedRoom.objects.get(public_id=reservation["rooms"][0]["id"])


# --------------------------------------------------------------------------
# Services
# --------------------------------------------------------------------------
def test_service_takes_its_price_and_adds_to_the_total(boss, book, parking, alpha):
    reservation = book(boss)
    charge = add(boss, reservation, parking)
    assert (charge["unit_price"], charge["amount"], charge["unit"]) == ("5.00", "10.00", "day")
    assert (charge["description"], charge["translations"], charge["company_name"]) == (
        "Паркинг",
        {"en": "Parking"},
        "Alpha",
    )
    child = add(boss, reservation, parking, age_group=str(AgeGroup.objects.get(name="Дете").public_id))
    assert child["amount"] == "4.00"
    after = reservation_of(boss, reservation)
    assert (after["total"], after["charged"], after["balance"]) == ("214.00", "14.00", "214.00")


def test_another_price_needs_a_reason_and_the_right(boss, book, parking, make_manager, hotel):
    reservation = book(boss)
    assert "price_reason" in errors(
        post(
            boss,
            "charges",
            {
                "reservation": reservation["id"],
                "hotel_service": str(parking.public_id),
                "day": day(10),
                "unit_price": "3",
            },
        )
    )
    charge = add(boss, reservation, parking, unit_price="3", price_reason="Редовен гост")
    assert (charge["list_price"], charge["amount"]) == ("5.00", "6.00")

    codes = ["reservations.view", "reservations.manage"]
    clerk = client_for(make_manager("clerk@example.com", properties=[hotel], codes=codes))
    response = post(
        clerk,
        "charges",
        {
            "reservation": reservation["id"],
            "hotel_service": str(parking.public_id),
            "day": day(10),
            "unit_price": "1",
            "price_reason": "Защото",
        },
    )
    assert response.status_code == 403
    add(clerk, reservation, parking)  # by the price list
    # Changing the quantity keeps the price agreed by someone else.
    response = patch(clerk, f"charges/{charge['id']}", {"quantity": "3"})
    assert response.status_code == 200, response.json()
    assert response.json()["amount"] == "9.00"


def test_services_of_the_hotel_for_the_reception(boss, parking, hotel, make_manager):
    codes = ["reservations.view", "reservations.manage"]
    clerk = client_for(make_manager("clerk@example.com", properties=[hotel], codes=codes))
    (offer,) = clerk.get(f"{API}charges/services/?property={hotel.public_id}").json()
    assert (offer["name"], offer["current_price"], offer["company_name"]) == ("Паркинг", "5.00", "Alpha")
    assert clerk.get(f"{API}hotel-services/").status_code == 403


def test_no_price_for_the_day(boss, book, parking):
    reservation = book(boss)
    assert "unit_price" in errors(
        post(
            boss,
            "charges",
            {
                "reservation": reservation["id"],
                "hotel_service": str(parking.public_id),
                "day": day(-60),
            },
        )
    )


def test_service_of_another_hotel_is_refused(boss, book, parking, other_hotel, alpha):
    reservation = book(boss)
    parking.outlet.property = other_hotel
    parking.outlet.save()
    assert "hotel_service" in errors(
        post(
            boss,
            "charges",
            {
                "reservation": reservation["id"],
                "hotel_service": str(parking.public_id),
                "day": day(10),
            },
        )
    )


def test_cancelled_service_is_not_charged_and_is_not_deleted(boss, book, parking):
    reservation = book(boss)
    charge = add(boss, reservation, parking)
    url = f"{API}charges/{charge['id']}/"
    assert boss.delete(url).status_code == 409
    assert "reason" in errors(post(boss, f"charges/{charge['id']}/cancel", {"reason": " "}))
    cancelled = post(boss, f"charges/{charge['id']}/cancel", {"reason": "Не е ползвал"}).json()
    assert (cancelled["is_cancelled"], cancelled["cancellation_reason"]) == (True, "Не е ползвал")
    assert reservation_of(boss, reservation)["total"] == "200.00"
    assert code(patch(boss, f"charges/{charge['id']}", {"quantity": "1"})) == "charge_cancelled"


# --------------------------------------------------------------------------
# Penalties
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("refundable", "free_days", "late_penalty", "cancellation", "no_show"),
    [
        (True, 7, "first_night", "0.00", "100.00"),  # arrival in 10 days
        (True, 14, "first_night", "100.00", "100.00"),
        (True, 14, "whole_stay", "200.00", "200.00"),
        (False, 0, "first_night", "200.00", "200.00"),
    ],
)
def test_penalty_is_proposed_by_the_policy(
    boss, book, plan, refundable, free_days, late_penalty, cancellation, no_show
):
    kind, value = ("whole", 0) if late_penalty == "whole_stay" else ("nights", 1)
    step = {"days": free_days, "kind": kind, "value": value}
    set_policy(plan, is_refundable=refundable, steps=[step], no_show_kind=kind, no_show_value=value)
    (room,) = book(boss)["rooms"]
    assert (room["cancellation_penalty"], room["no_show_penalty"]) == (cancellation, no_show)


def test_an_inquiry_costs_nothing(boss, book, plan):
    set_policy(plan, is_refundable=False)
    (room,) = book(boss, confirmed=False, hold_until=day(3))["rooms"]
    assert (room["cancellation_penalty"], room["no_show_penalty"]) == ("0.00", None)


def test_cancelling_late_charges_the_penalty(boss, book, plan):
    set_policy(plan, steps=[TWO_WEEKS])
    reservation = book(boss)
    response = post(boss, f"reservations/{reservation['id']}/cancel", {"reason": "Болест"})
    assert response.status_code == 200, response.json()
    assert (response.json()["total"], response.json()["charged"]) == ("100.00", "100.00")
    (penalty,) = Charge.objects.all()
    assert (penalty.kind, penalty.amount, penalty.vat_category.name) == ("penalty", D(100), "Неустойки")
    assert penalty.description.startswith("Неустойка за анулиране: Double")
    assert penalty.translations["en"].startswith("Penalty for a cancellation: Double")


def test_lower_penalty_needs_a_reason_and_the_right(boss, book, plan, make_manager, hotel):
    set_policy(plan, steps=[TWO_WEEKS])
    reservation = book(boss)
    room = reservation["rooms"][0]["id"]
    url = f"reservations/{reservation['id']}/cancel"
    lower = {"penalties": [{"reserved_room": room, "amount": "30"}]}
    assert "penalty_reason" in errors(post(boss, url, lower))

    clerk = client_for(
        make_manager(
            "clerk@example.com", properties=[hotel], codes=["reservations.view", "reservations.manage"]
        )
    )
    assert post(clerk, url, {**lower, "penalty_reason": "Стар клиент"}).status_code == 403
    response = post(boss, url, {**lower, "penalty_reason": "Стар клиент"})
    assert response.json()["total"] == "30.00"
    assert Charge.objects.get().price_reason == "Стар клиент"


def test_waived_penalty_charges_nothing(boss, book, plan):
    set_policy(plan, is_refundable=False)
    (room,) = book(boss)["rooms"]
    data = {"reason": "Грешка", "penalty": "0", "penalty_reason": "Наша грешка"}
    assert post(boss, f"reserved-rooms/{room['id']}/cancel", data).status_code == 200
    assert not Charge.objects.exists()


def test_no_show_is_charged_and_reopening_takes_it_back(boss, book):
    reservation = book(boss, {"arrival": day(0), "departure": day(2)})
    room = reservation["rooms"][0]["id"]
    assert post(boss, f"reserved-rooms/{room}/no-show").status_code == 200
    penalty = Charge.objects.get()
    assert penalty.description.startswith("Неустойка за неявяване")
    assert reservation_of(boss, reservation)["total"] == "100.00"

    assert post(boss, f"reserved-rooms/{room}/reopen").status_code == 200
    penalty.refresh_from_db()
    assert (penalty.is_cancelled, penalty.cancellation_reason) == (True, "Анулирането е отменено.")
    assert reservation_of(boss, reservation)["total"] == "200.00"


def test_penalty_amount_can_be_changed_later(boss, book, plan):
    set_policy(plan, steps=[TWO_WEEKS])
    reservation = book(boss)
    post(boss, f"reservations/{reservation['id']}/cancel", {"reason": ""})
    penalty = Charge.objects.get()
    assert "price_reason" in errors(patch(boss, f"charges/{penalty.public_id}", {"unit_price": "50"}))
    data = {"unit_price": "50", "price_reason": "Договорихме се"}
    assert patch(boss, f"charges/{penalty.public_id}", data).json()["amount"] == "50.00"


def test_deleting_a_reservation_with_charges(boss, book, parking):
    reservation = book(boss)
    add(boss, reservation, parking)
    assert boss.delete(f"{API}reservations/{reservation['id']}/").status_code == 204
    assert room_of(reservation).charges.count() == 0  # the service was for the whole reservation
