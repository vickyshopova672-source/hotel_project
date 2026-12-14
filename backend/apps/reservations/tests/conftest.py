import pytest

from apps.nomenclatures.models import MealPlan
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
