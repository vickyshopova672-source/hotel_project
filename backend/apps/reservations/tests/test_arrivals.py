"""Guests who come one by one, earlier or later than agreed."""

from datetime import datetime, time, timedelta

import pytest
from django.utils import timezone

from apps.reservations.models import Guest, ReservedRoom

from .helpers import API, code, day, errors, patch, post, price_list
from .test_guests import act, foreigner, person

pytestmark = pytest.mark.django_db


@pytest.fixture
def booked(boss, book, rooms):
    """Room 101 for two, with both guests entered. 100 a night."""

    def _booked(arrival, departure, **stay):
        room = {"arrival": day(arrival), "departure": day(departure), "room": str(rooms[0].public_id), **stay}
        reserved = book(boss, room)["rooms"][0]
        ids = [post(boss, "guests", data).json()["id"] for data in (person(reserved), foreigner(reserved))]
        return reserved, ids

    return _booked


def past(reserved, number):
    """As if the reservation had been made for ``number`` days earlier."""
    moment = timedelta(days=number)
    record = ReservedRoom.objects.get(public_id=reserved["id"])
    record.arrival -= moment
    record.departure -= moment
    record.save()
    for night in record.nights.order_by("day"):
        night.day -= moment
        night.save()


def names(client, state):
    found = client.get(f"{API}guests/?state={state}").json()["results"]
    return sorted(guest["first_name"] for guest in found)


# --------------------------------------------------------------------------
# One by one
# --------------------------------------------------------------------------
def test_one_guest_is_enough(boss, booked):
    room, (ivan, anna) = booked(0, 3)
    response = act(boss, room, "check-in", {"guests": [ivan]})
    assert response.status_code == 200, response.json()
    assert (response.json()["status"], response.json()["price"]) == ("checked_in", "300.00")
    assert (names(boss, "in_house"), names(boss, "expected")) == (["Иван"], ["Anna"])

    assert post(boss, f"guests/{anna}/arrive").json()["arrived_at"]
    assert code(post(boss, f"guests/{anna}/arrive")) == "has_arrived"
    assert names(boss, "in_house") == ["Anna", "Иван"]


def test_the_other_guest_need_not_be_entered(boss, book, rooms):
    stay = {"arrival": day(0), "departure": day(2), "room": str(rooms[0].public_id)}
    room = book(boss, stay)["rooms"][0]
    post(boss, "guests", person(room))
    assert act(boss, room, "check-in").status_code == 200
    # Entered at the reception during the stay: has arrived.
    assert post(boss, "guests", foreigner(room)).json()["arrived_at"]


def test_who_can_be_checked_in(boss, booked, book, rooms):
    room, (ivan, anna) = booked(0, 3)
    assert code(act(boss, room, "check-in", {"guests": []})) == "no_guests"
    assert code(post(boss, f"guests/{anna}/arrive")) == "not_checked_in"
    other = book(boss, {"arrival": day(0), "departure": day(1), "room": str(rooms[1].public_id)})["rooms"][0]
    assert "guests" in errors(act(boss, other, "check-in", {"guests": [ivan]}))


def test_arrival_marked_by_mistake(boss, booked):
    room, (ivan, anna) = booked(0, 3)
    act(boss, room, "check-in")
    assert post(boss, f"guests/{anna}/undo-arrive").json()["arrived_at"] is None
    assert code(post(boss, f"guests/{ivan}/undo-arrive")) == "last_guest"
    post(boss, f"guests/{anna}/arrive")
    Guest.objects.update(arrived_at=timezone.now() - timedelta(days=1))
    assert code(post(boss, f"guests/{anna}/undo-arrive")) == "too_late"


def test_expected_guest_does_not_count_as_present(boss, booked):
    room, (ivan, anna) = booked(0, 3)
    act(boss, room, "check-in", {"guests": [ivan]})
    assert code(post(boss, f"guests/{ivan}/leave")) == "last_guest"
    assert code(post(boss, f"guests/{anna}/leave")) == "not_checked_in"
    assert code(boss.delete(f"{API}guests/{ivan}/")) == "last_guest"
    assert boss.delete(f"{API}guests/{anna}/").status_code == 204
    assert post(boss, f"guests/{anna}/restore").json()["arrived_at"] is None


def test_who_never_came_is_not_in_the_register(boss, booked):
    room, (ivan, anna) = booked(0, 3)
    act(boss, room, "check-in", {"guests": [ivan]})
    assert act(boss, room, "check-out").status_code == 200
    assert names(boss, "left") == ["Иван"]
    forgotten = Guest.all_objects.get(public_id=anna)
    assert forgotten.is_deleted and forgotten.last_name == "" and forgotten.document_number == ""


# --------------------------------------------------------------------------
# Earlier
# --------------------------------------------------------------------------
def test_earlier_guests_pay_the_new_nights_by_the_list(boss, booked, plan, double):
    room, _ids = booked(2, 5)
    price_list(plan, double, "75")
    assert code(act(boss, room, "check-in")) == "arrival_in_future"
    offer = boss.get(f"{API}reserved-rooms/{room['id']}/arrival-today/").json()
    assert (offer["nights"], offer["amount"], offer["price"], offer["problem"]) == (2, "150.00", "450.00", "")
    assert [free["number"] for free in offer["free_rooms"]] == ["101", "102"]
    assert ReservedRoom.objects.get().price == 300  # asking changes nothing

    changed = act(boss, room, "check-in", {"from_today": True}).json()
    assert (changed["arrival"], changed["price"], changed["status"]) == (day(0), "450.00", "checked_in")
    assert [night["amount"] for night in changed["nights"]] == ["75.00"] * 2 + ["100.00"] * 3


def test_earlier_with_an_agreed_price(boss, booked):
    room, _ids = booked(1, 3, manual_price="150", manual_price_reason="Постоянен клиент")
    changed = act(boss, room, "check-in", {"from_today": True}).json()
    assert (changed["price"], changed["manual_price"]) == ("250.00", "250.00")
    assert [night["amount"] for night in changed["nights"]] == ["100.00", "75.00", "75.00"]


def test_earlier_in_another_room_or_not_at_all(boss, book, booked, rooms):
    room, _ids = booked(1, 3)
    book(boss, {"arrival": day(0), "departure": day(1), "room": str(rooms[0].public_id)})
    offer = boss.get(f"{API}reserved-rooms/{room['id']}/arrival-today/").json()
    assert [free["number"] for free in offer["free_rooms"]] == ["102"]
    assert "room" in errors(act(boss, room, "check-in", {"from_today": True}))

    in_the_way = book(boss, {"arrival": day(0), "departure": day(1)})
    offer = boss.get(f"{API}reserved-rooms/{room['id']}/arrival-today/").json()
    assert offer["problem"] and offer["free_rooms"] == []
    data = {"from_today": True, "room": str(rooms[1].public_id)}
    assert "room_type" in errors(act(boss, room, "check-in", data))
    assert ReservedRoom.objects.get(public_id=room["id"]).nights.count() == 2

    boss.delete(f"{API}reservations/{in_the_way['id']}/")
    changed = act(boss, room, "check-in", data).json()
    assert (changed["room_number"], changed["arrival"]) == ("102", day(0))


# --------------------------------------------------------------------------
# Later
# --------------------------------------------------------------------------
@pytest.mark.parametrize(("from_today", "arrival", "price"), [(False, -1, "300.00"), (True, 0, "200.00")])
def test_missed_nights(boss, booked, from_today, arrival, price):
    room, _ids = booked(0, 3)
    past(room, 1)
    offer = boss.get(f"{API}reserved-rooms/{room['id']}/arrival-today/").json()
    assert (offer["nights"], offer["amount"], offer["price"]) == (-1, "-100.00", "200.00")
    changed = act(boss, room, "check-in", {"from_today": from_today}).json()
    assert (changed["arrival"], changed["price"]) == (day(arrival), price)
    assert sum(float(night["amount"]) for night in changed["nights"]) == float(price)


def test_stay_that_is_over(boss, booked):
    room, _ids = booked(0, 1)
    past(room, 1)
    assert boss.get(f"{API}reserved-rooms/{room['id']}/arrival-today/").json()["problem"]
    assert code(act(boss, room, "check-in", {"from_today": True})) == "stay_is_over"


# --------------------------------------------------------------------------
# Who slept here
# --------------------------------------------------------------------------
def at(number, hour):
    moment = datetime.combine(timezone.localdate() + timedelta(days=number), time(hour))
    return timezone.make_aware(moment)


def test_persons_by_night(boss, booked):
    room, (ivan, anna) = booked(0, 4)
    record = ReservedRoom.objects.get()
    tonight = timezone.localdate()

    def persons():
        fresh = ReservedRoom.objects.get(pk=record.pk)
        return [fresh.persons_on(tonight + timedelta(days=number)) for number in range(-2, 2)]

    assert persons() == [2, 2, 2, 2]  # by the reservation
    act(boss, room, "check-in", {"guests": [ivan]})
    past(room, 2)
    Guest.objects.filter(public_id=ivan).update(arrived_at=at(-2, 14))
    assert persons() == [1, 1, 2, 2]  # tonight the other one may still come
    # Came at 2 in the night: slept here the night before.
    Guest.objects.filter(public_id=anna).update(arrived_at=at(0, 2))
    assert persons() == [1, 2, 2, 2]
    Guest.objects.filter(public_id=ivan).update(left_at=at(-1, 10))
    assert persons() == [1, 1, 2, 2]


def test_rights_to_mark_arrivals(boss, booked, hotel, make_manager):
    from apps.conftest import client_for

    room, (ivan, anna) = booked(0, 3)
    act(boss, room, "check-in", {"guests": [ivan]})
    reader = client_for(make_manager("r@example.com", properties=[hotel], codes=["guests.view"]))
    assert post(reader, f"guests/{anna}/arrive").status_code == 403
    stranger = client_for(make_manager("s@example.com", codes=["guests.view", "guests.manage"]))
    assert post(stranger, f"guests/{anna}/arrive").status_code == 404
    assert patch(boss, f"guests/{anna}", {"first_name": "Ана"}).status_code == 200
