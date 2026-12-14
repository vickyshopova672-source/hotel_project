from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.conftest import client_for
from apps.nomenclatures.models import AgeGroup, MealPlan, PaymentMethod
from apps.parties.models import Client
from apps.pricing.models import ExtraPersonCharge, RatePlan
from apps.pricing.services import set_prices
from apps.reservations.models import Reservation, ReservedNight, ReservedRoom
from apps.reservations.services import distribute
from apps.rooms.models import Room, RoomOutage, RoomType

pytestmark = pytest.mark.django_db
API = "/api/v1/"
D = Decimal


def day(number: int) -> str:
    """Days from today."""
    return str(timezone.localdate() + timedelta(days=number))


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


def price_list(plan, room_type, price, start=-30, end=90):
    today = timezone.localdate()
    period = {"date_from": today + timedelta(days=start), "date_to": today + timedelta(days=end)}
    set_prices(plan, **period, weekdays=range(1, 8), prices={room_type: D(price)})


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


# --------------------------------------------------------------------------
# Creating
# --------------------------------------------------------------------------
def test_reservation_with_two_rooms(boss, book, hotel):
    created = book(boss, {}, {"departure": day(11), "adults": 1}, deposit_amount="50", deposit_due=day(3))
    assert created["number"] == 1
    assert created["status"] == "confirmed"
    assert (created["arrival"], created["departure"]) == (day(10), day(12))
    assert [room["price"] for room in created["rooms"]] == ["200.00", "100.00"]
    assert (created["total"], created["paid"], created["balance"]) == ("300.00", "0.00", "300.00")
    assert len(created["rooms"][0]["nights"]) == 2
    assert free(boss, hotel) == 0
    assert free(boss, hotel, 11, 12) == 1
    assert free(boss, hotel, 12, 14) == 2  # the day of departure is free


def test_numbers_are_per_hotel(boss, book, other_hotel, maria):
    book(boss)
    assert book(boss)["number"] == 2
    Reservation.objects.create(property=other_hotel, client=maria, number=1)


def test_all_rooms_or_nothing(boss, book):
    error = book(boss, {}, {}, {}, status=400)["error"]["details"]
    assert "Няма свободна стая" in error["room_type"][0]
    assert not Reservation.all_objects.exists()
    assert "rooms" in errors_of(book(boss, rooms=[], status=400))


def errors_of(body):
    return body["error"]["details"]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"departure": day(10)}, "departure"),
        ({"arrival": day(-5), "departure": day(-3)}, "departure"),
        ({"adults": 4}, "adults"),
        ({"adults": 3}, "rate_plan"),  # no charge for an extra guest
        ({"arrival": day(89), "departure": day(95)}, "rate_plan"),  # no price after day 90
        ({"manual_price": "150"}, "manual_price_reason"),
    ],
)
def test_wrong_room(boss, book, change, field):
    assert field in errors_of(book(boss, change, status=400))


def test_records_of_another_hotel(boss, book, other_hotel, plan):
    foreign = RoomType.objects.create(
        property=other_hotel, name="X", code="X", standard_occupancy=2, max_adults=2, max_occupancy=2
    )
    body = book(boss, {"room_type": str(foreign.public_id)}, status=400)
    assert "room_type" in errors_of(body)


def test_client_must_be_active(boss, book, maria):
    Client.objects.filter(pk=maria.pk).update(is_active=False)
    assert "client" in errors_of(book(boss, status=400))


# --------------------------------------------------------------------------
# Free rooms
# --------------------------------------------------------------------------
def test_rooms_that_cannot_be_sold_are_not_free(boss, hotel, rooms, plan):
    assert free(boss, hotel) == 2
    today = timezone.localdate()
    outage = {"room": rooms[0], "valid_from": today, "reason": "x"}
    record = RoomOutage.objects.create(valid_to=today + timedelta(days=10), **outage)
    assert free(boss, hotel) == 1  # the last day is included
    assert free(boss, hotel, 11, 13) == 2
    RoomOutage.objects.filter(pk=record.pk).update(valid_to=None)
    assert free(boss, hotel, 50, 51) == 1
    Room.objects.filter(pk=rooms[1].pk).update(is_active=False)
    assert free(boss, hotel) == 0


def test_changed_room_counts_as_free(boss, book, hotel):
    created = book(boss, {}, {})
    stay = {"property": str(hotel.public_id), "arrival": day(10), "departure": day(12), "adults": 2}
    stay["reserved_room"] = created["rooms"][0]["id"]
    assert post(boss, "room-offers", stay).json()[0]["free"] == 1


def test_room_number(boss, book, rooms):
    first, second = book(boss)["rooms"][0], book(boss)["rooms"][0]
    number = {"room": str(rooms[0].public_id)}
    assert patch(boss, f"reserved-rooms/{first['id']}", number).json()["room_number"] == "101"
    assert "room" in errors(patch(boss, f"reserved-rooms/{second['id']}", number))
    choice = boss.get(f"{API}reserved-rooms/{second['id']}/free-rooms/").json()
    assert [room["number"] for room in choice] == ["102"]
    # Its own room stays among the choices.
    own = boss.get(f"{API}reserved-rooms/{first['id']}/free-rooms/").json()
    assert [room["number"] for room in own] == ["101", "102"]


def test_changing_the_type_removes_the_room(boss, book, hotel, rooms, plan):
    suite = RoomType.objects.create(
        property=hotel, name="Suite", code="S", standard_occupancy=2, max_adults=2, max_occupancy=2
    )
    Room.objects.create(property=hotel, room_type=suite, number="201", floor=2)
    price_list(plan, suite, "250")
    room = book(boss, {"room": str(rooms[0].public_id)})["rooms"][0]
    changed = patch(boss, f"reserved-rooms/{room['id']}", {"room_type": str(suite.public_id)}).json()
    assert changed["room"] is None
    assert changed["price"] == "500.00"


# --------------------------------------------------------------------------
# Price
# --------------------------------------------------------------------------
def test_agreed_nights_keep_their_price(boss, book, double, plan):
    room = book(boss)["rooms"][0]
    path = f"reserved-rooms/{room['id']}"
    price_list(plan, double, "150")
    assert boss.get(f"{API}{path}/").json()["price"] == "200.00"
    # One more night: only it is at the new price.
    longer = patch(boss, path, {"departure": day(13)}).json()
    assert [night["amount"] for night in longer["nights"]] == ["100.00", "100.00", "150.00"]
    assert longer["price"] == "350.00"
    # Other guests: the whole stay is calculated again.
    assert patch(boss, path, {"adults": 1}).json()["price"] == "450.00"


def test_manual_price(boss, book, double):
    room = book(boss)["rooms"][0]
    path = f"reserved-rooms/{room['id']}"
    changed = patch(boss, path, {"manual_price": "99.99", "manual_price_reason": "Постоянен гост"}).json()
    assert (changed["price"], changed["calculated_price"]) == ("99.99", "200.00")
    assert sorted(night["amount"] for night in changed["nights"]) == ["49.99", "50.00"]
    back = patch(boss, path, {"manual_price": None}).json()
    assert (back["price"], back["manual_price_reason"]) == ("200.00", "")
    # Also possible where the price list is empty.
    late = {"arrival": day(89), "departure": day(92), "manual_price": "300", "manual_price_reason": "x"}
    assert patch(boss, path, late).json()["calculated_price"] is None


def test_distribute_loses_no_cent():
    assert distribute(D("100"), [None, D(5), D(5)]) == [D("33.33"), D("33.34"), D("33.33")]
    assert distribute(D("90"), [D(100), D(200)]) == [D("30.00"), D("60.00")]
    assert distribute(D("10"), [D(0), D(0)]) == [D("5.00"), D("5.00")]


def test_manual_price_needs_its_own_right(boss, book, hotel, make_manager):
    codes = ["reservations.view", "reservations.manage"]
    reception = client_for(make_manager("r@example.com", properties=[hotel], codes=codes))
    agreed = {"manual_price": "1", "manual_price_reason": "x"}
    book(reception, agreed, status=403)
    room = book(reception)["rooms"][0]
    path = f"reserved-rooms/{room['id']}"
    assert patch(reception, path, agreed).status_code == 403
    assert patch(boss, path, agreed).status_code == 200
    # The rest can still be changed, and the agreed price stays.
    assert patch(reception, path, {"departure": day(11)}).json()["price"] == "1.00"
    assert patch(reception, path, {"manual_price": None}).status_code == 403


# --------------------------------------------------------------------------
# Inquiries and statuses
# --------------------------------------------------------------------------
def test_inquiry_keeps_the_rooms_until_its_term(boss, book, hotel):
    assert "hold_until" in errors_of(book(boss, confirmed=False, status=400))
    assert "hold_until" in errors_of(book(boss, confirmed=False, hold_until=day(-1), status=400))
    inquiry = book(boss, {}, {}, confirmed=False, hold_until=day(0))
    path = f"reservations/{inquiry['id']}"
    assert inquiry["status"] == "inquiry"
    assert free(boss, hotel) == 0

    Reservation.objects.update(hold_until=timezone.localdate() - timedelta(days=1))
    assert free(boss, hotel) == 2
    assert boss.get(f"{API}{path}/").json()["is_expired"] is True
    assert post(boss, f"{path}/confirm").json()["status"] == "confirmed"
    assert free(boss, hotel) == 0


def test_expired_inquiry_does_not_take_back_sold_rooms(boss, book):
    inquiry = book(boss, {}, {}, confirmed=False, hold_until=day(0))
    path = f"reservations/{inquiry['id']}"
    Reservation.objects.update(hold_until=timezone.localdate() - timedelta(days=1))
    book(boss)
    assert "room_type" in errors(post(boss, f"{path}/confirm"))
    assert "room_type" in errors(patch(boss, path, {"hold_until": day(5)}))
    assert boss.get(f"{API}{path}/").json()["status"] == "inquiry"


def test_cancelling_frees_the_rooms(boss, book, hotel):
    created = book(boss, {}, {})
    path = f"reservations/{created['id']}"
    room = f"reserved-rooms/{created['rooms'][0]['id']}"
    assert post(boss, f"{room}/cancel", {"reason": "Болест"}).json()["cancellation_reason"] == "Болест"
    assert boss.get(f"{API}{path}/").json()["total"] == "200.00"
    assert free(boss, hotel) == 1
    assert code(patch(boss, room, {"adults": 1})) == "room_not_open"

    assert post(boss, f"{path}/cancel").json()["status"] == "cancelled"
    assert code(post(boss, f"{path}/cancel")) == "nothing_to_cancel"
    assert free(boss, hotel) == 2

    assert post(boss, f"{room}/reopen").json()["status"] == "confirmed"
    book(boss)
    other = f"reserved-rooms/{created['rooms'][1]['id']}"
    assert "room_type" in errors(post(boss, f"{other}/reopen"))


def test_no_show_only_after_the_arrival_date(boss, book, hotel):
    future = book(boss)["rooms"][0]
    assert code(post(boss, f"reserved-rooms/{future['id']}/no-show")) == "not_due_yet"
    today = book(boss, {"arrival": day(0), "departure": day(2)})["rooms"][0]
    assert post(boss, f"reserved-rooms/{today['id']}/no-show").json()["status"] == "no_show"
    assert free(boss, hotel, 0, 2) == 2


def test_adding_and_deleting_rooms(boss, book, double, plan, hotel):
    created = book(boss, confirmed=False, hold_until=day(2))
    only = f"{API}reserved-rooms/{created['rooms'][0]['id']}/"
    assert code(boss.delete(only)) == "last_room"
    added = post(boss, "reserved-rooms", {**stay_data(double, plan), "reservation": created["id"]})
    assert added.json()["status"] == "inquiry"
    assert boss.delete(only).status_code == 204
    assert free(boss, hotel) == 1
    book(boss)
    assert "room_type" in errors(boss.post(f"{only}restore/"))


def test_deleted_reservation_frees_the_rooms(boss, book, hotel):
    url = f"{API}reservations/{book(boss, {}, {})['id']}/"
    assert boss.delete(url).status_code == 204
    assert free(boss, hotel) == 2
    book(boss)
    assert "room_type" in errors(boss.post(f"{url}restore/"))
    assert Reservation.objects.count() == 1


def test_deleted_reservation_does_not_keep_records_in_use(boss, book, rooms):
    reservation = f"{API}reservations/{book(boss, {'room': str(rooms[0].public_id)})['id']}/"
    room = f"{API}rooms/{rooms[0].public_id}/"
    assert boss.delete(room).status_code == 409
    assert boss.delete(reservation).status_code == 204
    assert boss.delete(room).status_code == 204
    # It cannot come back with a room that does not exist any more.
    assert boss.post(f"{reservation}restore/").status_code == 409
    assert boss.post(f"{room}restore/").status_code == 200
    assert boss.post(f"{reservation}restore/").status_code == 200


# --------------------------------------------------------------------------
# Payments
# --------------------------------------------------------------------------
def test_payments(boss, book):
    created = book(boss)
    method = str(PaymentMethod.objects.first().public_id)
    data = {"reservation": created["id"], "paid_on": day(0), "method": method}
    paid = post(boss, "payments", {**data, "amount": "80"}).json()
    assert "amount" in errors(post(boss, "payments", {**data, "amount": "81", "is_refund": True}))
    assert post(boss, "payments", {**data, "amount": "30", "is_refund": True}).status_code == 201
    assert "paid_on" in errors(post(boss, "payments", {**data, "amount": "1", "paid_on": day(1)}))
    url = f"{API}reservations/{created['id']}/"
    record = boss.get(url).json()
    assert (record["paid"], record["balance"]) == ("50.00", "150.00")
    assert "amount" in errors(boss.delete(f"{API}payments/{paid['id']}/"))
    assert boss.delete(url).status_code == 409


# --------------------------------------------------------------------------
# Lists, rights, personal data
# --------------------------------------------------------------------------
def test_list_filters(boss, book):
    soon = book(boss, {"arrival": day(0), "departure": day(1)})
    later = book(boss, {"arrival": day(20), "departure": day(21)})

    def numbers(**query):
        return [row["number"] for row in boss.get(f"{API}reservations/", query).json()["results"]]

    assert numbers() == [later["number"], soon["number"]]
    assert numbers(ordering="first_arrival") == [soon["number"], later["number"]]
    assert numbers(period="arriving") == numbers(period="current") == [soon["number"]]
    assert numbers(period="upcoming") == [later["number"]]
    assert numbers(period="past") == []
    assert numbers(search="иванова") == [later["number"], soon["number"]]
    post(boss, f"reservations/{later['id']}/cancel")
    assert numbers(status="cancelled") == [later["number"]]
    assert numbers(period="upcoming") == []


def test_number_of_queries_does_not_grow(boss, book, django_assert_max_num_queries):
    for start in range(5):
        stay = {"arrival": day(40 + start), "departure": day(41 + start)}
        book(boss, stay, stay)
    with django_assert_max_num_queries(14):
        assert boss.get(f"{API}reservations/").json()["count"] == 5


def test_rights_and_hotels(boss, book, hotel, other_hotel, make_manager):
    created = book(boss)
    path = f"reservations/{created['id']}"
    viewer = client_for(make_manager("v@example.com", properties=[hotel], codes=["reservations.view"]))
    assert viewer.get(f"{API}{path}/").status_code == 200
    assert free(viewer, hotel) == 1
    assert post(viewer, f"{path}/cancel").status_code == 403
    book(viewer, status=403)
    codes = ["reservations.view", "reservations.manage"]
    stranger = client_for(make_manager("s@example.com", properties=[other_hotel], codes=codes))
    assert stranger.get(f"{API}reservations/").json()["count"] == 0
    assert post(stranger, f"{path}/cancel").status_code == 404
    assert stranger.get(f"{API}reserved-rooms/").json()["count"] == 0
    assert "property" in errors_of(book(stranger, status=400))


def test_anonymizing_a_client_reaches_the_reservations(boss, book, maria):
    created = book(boss, notes="Мария идва с куче", external_reference="BK-7")
    path = f"reservations/{created['id']}"
    anonymize = f"clients/{maria.public_id}/anonymize"
    assert code(post(boss, anonymize)) == "client_has_reservations"
    patch(boss, path, {"notes": "Мария се отказа"})
    post(boss, f"{path}/cancel", {"reason": "Мария е болна"})

    exported = post(boss, f"clients/{maria.public_id}/export-data").json()["related"]["reservations"]
    assert exported[0]["rooms"][0]["price"] == "200.00"

    assert post(boss, anonymize).status_code == 200
    everything = "".join(
        str(list(manager.values()))
        for manager in (
            Reservation.objects,
            Reservation.history,
            ReservedRoom.objects,
            ReservedRoom.history,
        )
    )
    assert "Мария" not in everything
    assert "BK-7" not in everything
    assert ReservedNight.objects.count() == 2


def test_extra_guest_is_in_the_price(boss, book, plan):
    adult = AgeGroup.objects.get(to_age=None)
    ExtraPersonCharge.objects.create(rate_plan=plan, age_group=adult, mode="amount", value=40)
    assert book(boss, {"adults": 3})["total"] == "280.00"


# --------------------------------------------------------------------------
# Room chart
# --------------------------------------------------------------------------
def chart(client, hotel, start=10, days=5):
    query = {"property": str(hotel.public_id), "date_from": day(start), "days": days}
    return client.get(f"{API}room-chart/", query)


def test_chart(boss, book, hotel, rooms, double):
    first = book(boss, {"room": str(rooms[0].public_id)})
    waiting = book(boss, {"arrival": day(11), "departure": day(30), "children_ages": [], "adults": 1})
    dropped = book(boss, {"arrival": day(13), "departure": day(14)})
    post(boss, f"reservations/{dropped['id']}/cancel")
    body = chart(boss, hotel).json()
    assert [room["number"] for room in body["rooms"]] == ["101", "102"]
    assert body["types"] == [{"id": str(double.public_id), "name": "Double", "free": [1, 0, 1, 1, 1]}]
    assert [(stay["number"], stay["room"]) for stay in body["stays"]] == [
        (first["number"], str(rooms[0].public_id)),
        (waiting["number"], None),
    ]
    assert body["stays"][0]["client_name"] == "Мария Иванова"
    assert (body["stays"][1]["arrival"], body["stays"][1]["departure"]) == (day(11), day(30))


def test_chart_shows_the_day_of_departure(boss, book, hotel):
    book(boss)
    assert len(chart(boss, hotel, start=12).json()["stays"]) == 1
    assert chart(boss, hotel, start=13).json()["stays"] == []
    assert chart(boss, hotel, start=5, days=5).json()["stays"] == []


def test_chart_hides_expired_inquiries(boss, book, hotel):
    book(boss, confirmed=False, hold_until=day(0))
    assert chart(boss, hotel).json()["stays"][0]["status"] == "inquiry"
    Reservation.objects.update(hold_until=timezone.localdate() - timedelta(days=1))
    assert chart(boss, hotel).json()["stays"] == []


def test_chart_rooms_that_cannot_be_sold(boss, book, hotel, rooms):
    book(boss, {"room": str(rooms[0].public_id)})
    Room.objects.update(is_active=False)
    body = chart(boss, hotel).json()
    assert [room["number"] for room in body["rooms"]] == ["101"]  # still has guests
    Room.objects.update(is_active=True)
    today = timezone.localdate()
    outage = {"valid_from": today, "valid_to": today + timedelta(days=10), "reason": "Ремонт"}
    RoomOutage.objects.create(room=rooms[1], **outage)
    assert [item["reason"] for item in chart(boss, hotel).json()["outages"]] == ["Ремонт"]
    assert chart(boss, hotel, start=11).json()["outages"] == []


def test_chart_rights_and_queries(
    boss, book, hotel, other_hotel, make_manager, django_assert_max_num_queries
):
    for start in range(4):
        book(boss, {"arrival": day(10 + start), "departure": day(11 + start)})
    with django_assert_max_num_queries(14):
        assert len(chart(boss, hotel).json()["stays"]) == 4
    assert "days" in errors(chart(boss, hotel, days=63))
    codes = ["reservations.view"]
    stranger = client_for(make_manager("s@example.com", properties=[other_hotel], codes=codes))
    assert "property" in errors(chart(stranger, hotel))
    outsider = client_for(make_manager("o@example.com", properties=[hotel], codes=["clients.view"]))
    assert chart(outsider, hotel).status_code == 403
