from datetime import timedelta

import pytest
from django.utils import timezone

from apps.conftest import client_for
from apps.nomenclatures.models import Amenity
from apps.organizations.models import Building
from apps.rooms.models import Room, RoomOutage, RoomType, natural_key

pytestmark = pytest.mark.django_db
API = "/api/v1/"


def make_type(hotel, code="DBL", **extra):
    values = {"standard_occupancy": 2, "max_adults": 2, "max_children": 1, "max_occupancy": 3, **extra}
    return RoomType.objects.create(property=hotel, code=code, name=f"Type {code}", **values)


@pytest.fixture
def double(hotel):
    return make_type(hotel)


@pytest.fixture
def room(hotel, double):
    return Room.objects.create(property=hotel, room_type=double, number="101", floor=1)


def post(client, path, data):
    return client.post(f"{API}{path}/", data, format="json")


def patch(client, record, path, data):
    return client.patch(f"{API}{path}/{record.public_id}/", data, format="json")


def errors(response):
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


def ids(*records):
    return [str(record.public_id) for record in records]


# --------------------------------------------------------------------------
# Types
# --------------------------------------------------------------------------
def type_data(hotel, **extra):
    return {
        "property": str(hotel.public_id),
        "code": "DBL",
        "name": "Двойна",
        "standard_occupancy": 2,
        "max_adults": 2,
        "max_children": 1,
        "max_occupancy": 3,
        **extra,
    }


def test_create_type_with_amenities(boss, hotel):
    shower = Amenity.objects.get(name="Душ")
    response = post(boss, "room-types", type_data(hotel, amenities=ids(shower)))
    assert response.status_code == 201, response.json()
    assert response.json()["amenities"] == ids(shower)
    assert RoomType.objects.get().amenities.get() == shower


@pytest.mark.parametrize(
    ("values", "field"),
    [
        ({"standard_occupancy": 4}, "standard_occupancy"),
        ({"max_adults": 4}, "max_adults"),
        ({"max_occupancy": 4}, "max_occupancy"),
        ({"standard_occupancy": 0}, "standard_occupancy"),
    ],
)
def test_occupancy_rules(boss, hotel, values, field):
    assert field in errors(post(boss, "room-types", type_data(hotel, **values)))


def test_type_code_is_unique_per_hotel(boss, hotel, other_hotel, double):
    assert "code" in errors(post(boss, "room-types", type_data(hotel, code="dbl")))
    assert post(boss, "room-types", type_data(other_hotel)).status_code == 201


def test_type_in_use_cannot_be_deleted(boss, double, room):
    response = boss.delete(f"{API}room-types/{double.public_id}/")
    assert response.status_code == 409
    assert response.json()["error"]["details"]["dependents"][0]["model"] == "rooms.room"


def test_amenity_in_use_cannot_be_deleted(boss, double, room):
    amenity = Amenity.objects.get(name="Душ")
    url = f"{API}amenities/{amenity.public_id}/"
    room.amenities.add(amenity)
    double.amenities.add(amenity)
    blocked = boss.delete(url).json()["error"]["details"]["dependents"]
    assert {item["model"] for item in blocked} == {"rooms.room", "rooms.roomtype"}
    room.amenities.clear()
    double.amenities.clear()
    assert boss.delete(url).status_code == 204


# --------------------------------------------------------------------------
# Rooms
# --------------------------------------------------------------------------
def test_create_room(boss, hotel, double, room):
    data = {"property": str(hotel.public_id), "room_type": str(double.public_id), "floor": 1}
    created = post(boss, "rooms", {**data, "number": "102"})
    assert created.status_code == 201
    assert created.json()["out_of_order"] is False
    assert "number" in errors(post(boss, "rooms", {**data, "number": "101"}))
    assert "floor" in errors(post(boss, "rooms", {**data, "number": "103", "floor": 101}))


def test_type_and_building_must_be_of_the_same_hotel(boss, hotel, other_hotel, room):
    foreign_type = make_type(other_hotel)
    foreign_building = Building.objects.create(property=other_hotel, name="A")
    assert "room_type" in errors(patch(boss, room, "rooms", {"room_type": str(foreign_type.public_id)}))
    assert "building" in errors(patch(boss, room, "rooms", {"building": str(foreign_building.public_id)}))


def test_rooms_are_sorted_naturally(boss, hotel, double):
    for number in ("10", "9", "2A", "100"):
        Room.objects.create(property=hotel, room_type=double, number=number, floor=0)
    rooms = boss.get(f"{API}rooms/", {"ordering": "number_key"}).json()["results"]
    assert [room["number"] for room in rooms] == ["2A", "9", "10", "100"]
    assert natural_key("A9") < natural_key("a10")


def test_history_shows_amenities_by_name(boss, room):
    amenity = Amenity.objects.get(name="Сейф")
    Room.objects.get().save()
    patch(boss, room, "rooms", {"amenities": ids(amenity)})
    latest = boss.get(f"{API}rooms/{room.public_id}/history/").json()[0]
    assert latest["changes"] == [{"field": "amenities", "old": [], "new": ["Сейф"]}]


def test_filters(boss, hotel, double, room):
    suite = make_type(hotel, "STE")
    Room.objects.create(property=hotel, room_type=suite, number="201", floor=2)

    def count(**params):
        return boss.get(f"{API}rooms/", params).json()["count"]

    assert count(property=hotel.public_id) == 2
    assert count(room_type=suite.public_id) == 1
    assert count(floor=2) == 1


# --------------------------------------------------------------------------
# Many rooms at once
# --------------------------------------------------------------------------
def bulk(client, hotel, room_type, *numbers, **extra):
    rooms = [{"number": number, "floor": 1, "room_type": str(room_type.public_id)} for number in numbers]
    return post(client, "rooms/bulk-create", {"property": str(hotel.public_id), "rooms": rooms, **extra})


def test_bulk_create(boss, hotel, double):
    assert bulk(boss, hotel, double, "101", "102", dry_run=True).json() == {"created": 0, "errors": []}
    assert not Room.objects.exists()
    assert bulk(boss, hotel, double, "101", "102").json() == {"created": 2, "errors": []}
    assert Room.objects.get(number="102").created_by is not None


def test_bulk_create_is_all_or_nothing(boss, hotel, other_hotel, double, room):
    result = bulk(boss, hotel, double, "101", "102", "102", "103").json()
    assert result["created"] == 0
    assert [error["index"] for error in result["errors"]] == [0, 2]
    assert Room.objects.count() == 1

    wrong_hotel = bulk(boss, hotel, make_type(other_hotel), "104").json()
    assert wrong_hotel["errors"][0]["message"] == "Видът стая е от друг хотел."


def test_bulk_update(boss, hotel, double, room):
    second = Room.objects.create(property=hotel, room_type=double, number="102", floor=1)
    safe, desk = Amenity.objects.get(name="Сейф"), Amenity.objects.get(name="Бюро")
    room.amenities.add(desk)
    suite = make_type(hotel, "STE")
    data = {
        "rooms": ids(room, second),
        "room_type": str(suite.public_id),
        "add_amenities": ids(safe),
        "remove_amenities": ids(desk),
    }
    assert post(boss, "rooms/bulk-update", data).json() == {"updated": 2}
    room.refresh_from_db()
    assert room.room_type == suite
    assert room.floor == 1  # not sent, not changed
    assert list(room.amenities.all()) == [safe]


def test_bulk_update_is_all_or_nothing(boss, hotel, other_hotel, room):
    foreign = Room.objects.create(property=other_hotel, room_type=make_type(other_hotel), number="1", floor=1)
    suite = make_type(hotel, "STE")
    data = {"rooms": ids(room, foreign), "room_type": str(suite.public_id)}
    assert "room_type" in errors(post(boss, "rooms/bulk-update", data))
    room.refresh_from_db()
    assert room.room_type.code == "DBL"
    assert "floor" in errors(post(boss, "rooms/bulk-update", {"rooms": ids(room), "floor": 101}))


# --------------------------------------------------------------------------
# Out of order
# --------------------------------------------------------------------------
def test_outage(boss, room):
    today = timezone.localdate()
    data = {"room": str(room.public_id), "reason": "Ремонт", "valid_from": str(today), "valid_to": str(today)}
    response = post(boss, "room-outages", data)
    assert response.status_code == 201
    assert response.json()["room_number"] == "101"
    assert boss.get(f"{API}rooms/{room.public_id}/").json()["out_of_order"] is True

    assert "valid_from" in errors(post(boss, "room-outages", {**data, "valid_to": None}))
    tomorrow = str(today + timedelta(days=1))
    assert post(boss, "room-outages", {**data, "valid_from": tomorrow, "valid_to": None}).status_code == 201

    outage = RoomOutage.objects.get(valid_from=today)
    url = f"{API}room-outages/{outage.public_id}/"
    assert boss.delete(url).status_code == 204
    assert boss.get(f"{API}rooms/{room.public_id}/").json()["out_of_order"] is False
    RoomOutage.objects.create(room=room, valid_from=today, valid_to=today, reason="Друго")
    assert "valid_from" in errors(boss.post(f"{url}restore/"))


def test_outages_do_not_block_deleting_the_room(boss, room):
    RoomOutage.objects.create(room=room, valid_from=timezone.localdate(), reason="Ремонт")
    url = f"{API}rooms/{room.public_id}/"
    assert boss.delete(url).status_code == 204
    assert boss.get(f"{API}room-outages/").json()["count"] == 0
    assert boss.post(f"{url}restore/").status_code == 200
    assert boss.get(f"{API}room-outages/").json()["count"] == 1


# --------------------------------------------------------------------------
# Rights
# --------------------------------------------------------------------------
def test_user_works_only_with_rooms_of_own_hotels(hotel, other_hotel, room, make_manager):
    foreign_type = make_type(other_hotel)
    foreign = Room.objects.create(property=other_hotel, room_type=foreign_type, number="1", floor=1)
    client = client_for(make_manager(properties=[hotel], codes=["rooms.view", "rooms.manage"]))

    assert [r["number"] for r in client.get(f"{API}rooms/").json()["results"]] == ["101"]
    assert client.get(f"{API}rooms/{foreign.public_id}/").status_code == 404
    assert "rooms" in errors(post(client, "rooms/bulk-update", {"rooms": ids(foreign), "floor": 2}))
    assert "property" in errors(bulk(client, other_hotel, foreign_type, "5"))
    assert len(client.get(f"{API}room-types/options/").json()) == 1


def test_viewer_cannot_change_rooms(hotel, double, room, make_manager):
    client = client_for(make_manager(properties=[hotel], codes=["rooms.view"]))
    assert client.get(f"{API}rooms/").status_code == 200
    assert bulk(client, hotel, double, "5").status_code == 403
    assert post(client, "rooms/bulk-update", {"rooms": ids(room), "floor": 2}).status_code == 403


def test_list_does_not_query_per_room(boss, hotel, double, django_assert_max_num_queries):
    for number in range(20):
        Room.objects.create(property=hotel, room_type=double, number=str(number), floor=0)
    with django_assert_max_num_queries(10):
        assert boss.get(f"{API}rooms/").json()["count"] == 20
