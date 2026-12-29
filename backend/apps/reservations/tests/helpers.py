"""Shared by the tests of the reservations."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.pricing.models import PaymentPolicy
from apps.pricing.services import save_policy, set_prices

API = "/api/v1/"
D = Decimal
TWO_WEEKS = {"days": 14, "kind": "nights", "value": 1}


def day(number: int) -> str:
    """Days from today."""
    return str(timezone.localdate() + timedelta(days=number))


def price_list(plan, room_type, price, start=-30, end=90):
    today = timezone.localdate()
    period = {"date_from": today + timedelta(days=start), "date_to": today + timedelta(days=end)}
    set_prices(plan, **period, weekdays=range(1, 8), prices={room_type: D(price)})


def set_policy(plan, name="Условия", **terms) -> PaymentPolicy:
    policy = PaymentPolicy(property=plan.property, name=name, **{"steps": [TWO_WEEKS], **terms})
    save_policy(policy)
    plan.policy = policy
    plan.save()
    return policy


def stay_data(room_type, plan, **extra):
    return {
        "room_type": str(room_type.public_id),
        "rate_plan": str(plan.public_id),
        "arrival": day(10),
        "departure": day(12),
        "adults": 2,
        **extra,
    }


def post(client, path, data=None):
    return client.post(f"{API}{path}/", data, format="json")


def patch(client, path, data):
    return client.patch(f"{API}{path}/", data, format="json")


def errors(response):
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


def code(response):
    return response.json()["error"]["code"]


def free(client, hotel, arrival=10, departure=12):
    stay = {"property": str(hotel.public_id), "arrival": day(arrival), "departure": day(departure)}
    (offer,) = post(client, "room-offers", {**stay, "adults": 2}).json()
    return offer["free"]
