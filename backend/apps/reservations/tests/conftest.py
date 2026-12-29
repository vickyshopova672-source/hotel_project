from datetime import timedelta

import pytest
from django.utils import timezone

from apps.catalog.models import HotelService, Service, ServiceCategory, ServicePrice
from apps.nomenclatures.models import AgeGroup, MealPlan, VatCategory
from apps.organizations.models import Outlet
from apps.parties.models import Client
from apps.pricing.models import RatePlan
from apps.rooms.models import Room, RoomType

from .helpers import post, price_list, stay_data


@pytest.fixture
def double(hotel):
    return RoomType.objects.create(
        property=hotel,
        name="Double",
        code="DBL",
        standard_occupancy=2,
        max_adults=3,
        max_children=1,
        max_occupancy=3,
    )


@pytest.fixture
def rooms(hotel, double):
    """Two rooms of the only type."""
    return [
        Room.objects.create(property=hotel, room_type=double, number=number, floor=1)
        for number in ("101", "102")
    ]


@pytest.fixture
def plan(hotel, double):
    plan = RatePlan.objects.create(property=hotel, name="BB", code="BB", meal_plan=MealPlan.objects.first())
    price_list(plan, double, "100")
    return plan


@pytest.fixture
def maria():
    return Client.objects.create(
        kind="person", first_name="Мария", last_name="Иванова", email="m@example.com"
    )


@pytest.fixture
def book(hotel, double, plan, rooms, maria):
    """Creates a reservation; ``stays`` are dicts that change the default room."""

    def _book(client, *stays, status=201, **extra):
        data = {
            "property": str(hotel.public_id),
            "client": str(maria.public_id),
            "rooms": [{**stay_data(double, plan), **stay} for stay in (stays or [{}])],
            **extra,
        }
        response = post(client, "reservations", data)
        assert response.status_code == status, response.json()
        return response.json()

    return _book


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
