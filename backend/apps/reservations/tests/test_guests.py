from datetime import date, timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.conftest import client_for
from apps.core.encryption import check_keys
from apps.nomenclatures.models import AgeGroup, Amenity
from apps.pricing.models import ExtraPersonCharge
from apps.reservations.models import Guest, ReservedRoom, RoomStay
from apps.reservations.personal_numbers import egn_birth_date, is_valid_egn, is_valid_lnch
from apps.rooms.models import Room, RoomType

from .helpers import API, code, day, errors, free, patch, post, price_list

pytestmark = pytest.mark.django_db

# Invented numbers with a correct check digit.
MAN, WOMAN, LNCH = "7501020023", "8012050018", "1000000001"


def person(room, **extra):
    return {
        "reserved_room": room["id"],
        "first_name": "Иван",
        "last_name": "Петров",
        "birth_date": "1975-01-02",
        "sex": "M",
        "citizenship": "BG",
        "personal_number": MAN,
        "document_type": "ICA",
        "document_number": "64 1234567",
        "document_issued_on": "2020-05-05",
        "document_country": "BG",
        **extra,
    }


def foreigner(room, **extra):
    names = {"first_name": "Anna", "last_name": "Schmidt", "sex": "F", "citizenship": "DE"}
    document = {"personal_number": "", "document_number": "C01X00T47", "document_country": "DE"}
    return person(room, **names, **document, **extra)


@pytest.fixture
def arriving(boss, book, rooms):
    """Two people with room 101, from today for three nights."""
    stay = {"arrival": day(0), "departure": day(3), "room": str(rooms[0].public_id)}
    created = book(boss, stay)
    return {**created["rooms"][0], "reservation": created["id"]}


@pytest.fixture
def staying(boss, arriving):
    for data in (person(arriving), foreigner(arriving)):
        assert post(boss, "guests", data).status_code == 201
    response = act(boss, arriving, "check-in")
    assert response.status_code == 200, response.json()
    return response.json()


def act(client, room, action, data=None):
    return post(client, f"reserved-rooms/{room['id']}/{action}", data)


def days_ago(room, number):
    """As if the guests had come earlier."""
    moment = timedelta(days=number)
    reserved = ReservedRoom.objects.get(public_id=room["id"])
    reserved.arrival -= moment
    reserved.departure -= moment
    reserved.checked_in_at -= moment
    reserved.save()
    for night in reserved.nights.order_by("day"):
        night.day -= moment
        night.save()
    for stay in reserved.room_stays.all():
        RoomStay.objects.filter(pk=stay.pk).update(start=stay.start - moment)
    return reserved


# --------------------------------------------------------------------------
# Numbers and encryption
# --------------------------------------------------------------------------
def test_personal_numbers():
    assert is_valid_egn(MAN) and is_valid_egn(WOMAN) and is_valid_lnch(LNCH)
    assert egn_birth_date(MAN) == date(1975, 1, 2)
    assert egn_birth_date("0542030000") == date(2005, 2, 3)
    assert egn_birth_date("9921010000") == date(1899, 1, 1)
    for wrong in ("7501020024", "7513020018", "7502300000", "123", "abcdefghij", "7561020018"):
        assert not is_valid_egn(wrong)
    assert not is_valid_lnch("1000000002")


def test_numbers_are_encrypted_in_the_database(boss, arriving):
    created = post(boss, "guests", person(arriving)).json()
    tables = ("reservations_guest", "reservations_historicalguest")
    with connection.cursor() as cursor:
        for table in tables:
            cursor.execute(f"SELECT * FROM {table}")  # noqa: S608
            stored = str(cursor.fetchall())
            assert "Петров" in stored
            assert MAN not in stored and "641234567" not in stored
    guest = Guest.objects.get(public_id=created["id"])
    assert (guest.personal_number, guest.document_number) == (MAN, "641234567")


def test_key_can_be_replaced(boss, arriving, settings):
    post(boss, "guests", person(arriving))
    new = "bmV3LWtleS1uZXcta2V5LW5ldy1rZXktMTIzNDU2Nzg="
    settings.PERSONAL_DATA_KEYS = [new, *settings.PERSONAL_DATA_KEYS]
    guest = Guest.objects.get()
    assert guest.personal_number == MAN
    guest.save()
    settings.PERSONAL_DATA_KEYS = [new]
    assert Guest.objects.get().personal_number == MAN


def test_start_is_refused_without_keys(settings):
    assert check_keys(None) == []
    settings.PERSONAL_DATA_KEYS = ["short"]
    assert check_keys(None)
    settings.PERSONAL_DATA_KEYS = []
    assert check_keys(None)


def test_whole_numbers_need_their_own_right(boss, arriving, hotel, make_manager):
    created = post(boss, "guests", person(arriving)).json()
    assert created["personal_number_masked"] == "••••23"
    assert MAN not in str(created) and "641234567" not in str(created)

    worker = client_for(
        make_manager("w@example.com", properties=[hotel], codes=["guests.manage", "guests.view"])
    )
    assert post(worker, f"guests/{created['id']}/reveal").status_code == 403
    assert not AuditEvent.objects.filter(event_type="guests.documents_viewed").exists()

    shown = post(boss, f"guests/{created['id']}/reveal").json()
    assert shown == {"personal_number": MAN, "document_number": "641234567"}
    event = AuditEvent.objects.get(event_type="guests.documents_viewed")
    assert event.target_id == created["id"]
    assert MAN not in str(event.data)


def test_history_hides_the_numbers(boss, arriving):
    created = post(boss, "guests", person(arriving)).json()
    patch(boss, f"guests/{created['id']}", {"document_number": "999888777"})
    entries = boss.get(f"{API}guests/{created['id']}/history/").json()
    assert entries[0]["changes"] == [{"field": "document_number", "old": "••••", "new": "••••"}]


# --------------------------------------------------------------------------
# Entering guests
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"personal_number": "7501020024"}, "personal_number"),
        ({"birth_date": "1975-01-03"}, "birth_date"),
        ({"birth_date": None}, "birth_date"),
        ({"sex": "F"}, "sex"),
        ({"citizenship": "QQ"}, "citizenship"),
        ({"personal_number": LNCH}, "personal_number"),
        ({"document_issued_on": "1970-01-01"}, "document_issued_on"),
        ({"document_country": "QQ"}, "document_country"),
    ],
)
def test_wrong_data(boss, arriving, change, field):
    assert field in errors(post(boss, "guests", person(arriving, **change)))


def test_foreigner_with_a_bulgarian_number(boss, arriving):
    created = post(boss, "guests", {**foreigner(arriving), "personal_number": LNCH})
    assert created.status_code == 201, created.json()


def test_what_is_missing(boss, arriving):
    data = person(arriving, personal_number="", document_number="", document_issued_on=None)
    created = post(boss, "guests", data).json()
    assert created["missing"] == ["personal_number", "document_number", "document_issued_on"]
    complete = post(boss, "guests", foreigner(arriving)).json()
    assert complete["missing"] == []
    (found,) = boss.get(f"{API}guests/?incomplete=true").json()["results"]
    assert found["id"] == created["id"]


def test_no_more_guests_than_agreed(boss, arriving):
    for data in (person(arriving), foreigner(arriving)):
        assert post(boss, "guests", data).status_code == 201
    third = post(boss, "guests", foreigner(arriving, middle_name="B"))
    assert third.status_code == 409 and code(third) == "room_is_full"


def test_earlier_stays_of_a_client(boss, staying, maria):
    assert boss.get(f"{API}guests/?client={maria.public_id}").json()["count"] == 0
    Guest.objects.filter(last_name="Петров").update(client=maria)
    assert boss.get(f"{API}guests/?client={maria.public_id}").json()["count"] == 1


def test_returning_guest(boss, staying, book, hotel, make_manager):
    def find(query, client=boss):
        return post(client, "guests/find", {"query": query}).json()

    assert [guest["full_name"] for guest in find("петр")] == ["Иван Петров"]
    assert [guest["full_name"] for guest in find("7501 020023")] == ["Иван Петров"]
    (earlier,) = find("c01x00t47")
    assert find("750102") == []
    assert post(boss, "guests/find", {"query": " "}).status_code == 400

    room = book(boss)["rooms"][0]
    data = {key: earlier[key] for key in ("first_name", "last_name", "birth_date", "sex", "citizenship")}
    copied = post(boss, "guests", {**data, "reserved_room": room["id"], "copy_from": earlier["id"]}).json()
    assert Guest.objects.get(public_id=copied["id"]).document_number == "C01X00T47"

    stranger = client_for(make_manager("s@example.com", codes=["guests.manage", "guests.view"]))
    assert find("петров", stranger) == []
    assert stranger.get(f"{API}guests/{earlier['id']}/").status_code == 404


# --------------------------------------------------------------------------
# Check-in
# --------------------------------------------------------------------------
def test_check_in(boss, staying):
    assert staying["status"] == "checked_in"
    assert staying["guest_count"] == 2
    assert [stay["number"] for stay in staying["room_stays"]] == ["101"]
    in_house = boss.get(f"{API}guests/?state=in_house&arrived_from={day(0)}&arrived_to={day(0)}").json()
    assert in_house["count"] == 2
    assert boss.get(f"{API}guests/?arrived_from={day(1)}").json()["count"] == 0
    assert boss.get(f"{API}guests/?state=expected").json()["count"] == 0


def test_check_in_needs_everything(boss, book, rooms, arriving):
    assert code(act(boss, arriving, "check-in")) == "guests_missing"
    later = book(boss, {"room": str(rooms[1].public_id)})["rooms"][0]
    assert code(act(boss, later, "check-in")) == "arrival_in_future"
    without_room = book(boss, {"arrival": day(0), "departure": day(1)})["rooms"][0]
    assert code(act(boss, without_room, "check-in")) == "no_room"


def test_inquiry_cannot_be_checked_in(boss, book, rooms):
    stay = {"arrival": day(0), "departure": day(1), "room": str(rooms[0].public_id)}
    inquiry = book(boss, stay, confirmed=False, hold_until=day(0))["rooms"][0]
    assert code(act(boss, inquiry, "check-in")) == "wrong_status"


def test_previous_guests_must_have_left(boss, book, rooms, staying):
    days_ago(staying, 3)  # should have left today
    stay = {"arrival": day(0), "departure": day(1), "adults": 1, "room": str(rooms[0].public_id)}
    following = book(boss, stay)["rooms"][0]
    post(boss, "guests", foreigner(following))
    assert code(act(boss, following, "check-in")) == "room_occupied"
    assert act(boss, staying, "check-out").status_code == 200
    assert act(boss, following, "check-in").status_code == 200


def test_undo_check_in_only_on_the_same_day(boss, staying):
    undone = act(boss, staying, "undo-check-in").json()
    assert (undone["status"], undone["room_stays"], undone["guest_count"]) == ("confirmed", [], 2)
    assert not Guest.objects.filter(arrived_at__isnull=False).exists()
    act(boss, staying, "check-in")
    days_ago(staying, 1)
    assert code(act(boss, staying, "undo-check-in")) == "too_late"


# --------------------------------------------------------------------------
# During the stay
# --------------------------------------------------------------------------
def test_only_some_things_change_after_check_in(boss, staying, rooms):
    path = f"reserved-rooms/{staying['id']}"
    for change in ({"arrival": day(1)}, {"room": str(rooms[1].public_id)}):
        assert code(patch(boss, path, change)) == "already_checked_in"
    assert "adults" in errors(patch(boss, path, {"adults": 1}))
    longer = patch(boss, path, {"departure": day(4)}).json()
    assert longer["price"] == "400.00"


def test_extended_stay_keeps_the_price_of_past_nights(boss, staying, plan, double):
    days_ago(staying, 2)
    adult = AgeGroup.objects.get(to_age=None)
    ExtraPersonCharge.objects.create(rate_plan=plan, age_group=adult, mode="amount", value=40)
    price_list(plan, double, "150")
    changed = patch(boss, f"reserved-rooms/{staying['id']}", {"adults": 3}).json()
    # Two nights at the old price, only tonight at the new one.
    assert [night["amount"] for night in changed["nights"]] == ["100.00", "100.00", "190.00"]


def test_moving_to_another_room(boss, book, hotel, rooms, staying):
    days_ago(staying, 1)
    suite = RoomType.objects.create(
        property=hotel, name="Suite", code="STE", standard_occupancy=2, max_adults=2, max_occupancy=2
    )
    better = Room.objects.create(property=hotel, room_type=suite, number="201", floor=2)
    better.amenities.add(Amenity.objects.get(name="Бюро"))
    offered = boss.get(f"{API}reserved-rooms/{staying['id']}/free-rooms/").json()
    assert [room["number"] for room in offered] == ["101", "102", "201"]
    assert [room["amenities"] for room in offered] == [[], [], ["Бюро"]]

    moved = act(boss, staying, "move", {"room": str(better.public_id)}).json()
    assert (moved["room_number"], moved["room_type_name"], moved["price"]) == ("201", "Suite", "300.00")
    first, second = moved["room_stays"]
    assert (first["number"], second["number"]) == ("101", "201")
    assert first["end"] == second["start"] and second["end"] is None
    assert "room" in errors(act(boss, staying, "move", {"room": str(better.public_id)}))

    chart = boss.get(f"{API}room-chart/?property={hotel.public_id}&date_from={day(-2)}&days=7").json()
    (stay,) = chart["stays"]
    assert stay["room"] == str(better.public_id) and stay["room_since"] == day(0)
    assert stay["earlier_rooms"] == [
        {"room": str(rooms[0].public_id), "date_from": day(-1), "date_to": day(0)}
    ]
    # Both double rooms are free again, and the only suite is taken.
    assert {row["name"]: row["free"][2] for row in chart["types"]} == {"Double": 2, "Suite": 0}


def test_moving_only_to_a_free_room(boss, book, rooms, staying):
    book(boss, {"arrival": day(1), "departure": day(2), "room": str(rooms[1].public_id)})
    assert act(boss, staying, "move", {"room": str(rooms[1].public_id)}).status_code == 400


def test_one_guest_leaves_earlier(boss, staying):
    first, second = Guest.objects.order_by("id")
    assert post(boss, f"guests/{first.public_id}/leave").json()["left_at"]
    assert code(post(boss, f"guests/{second.public_id}/leave")) == "last_guest"
    assert code(boss.delete(f"{API}guests/{first.public_id}/")) == "has_stayed"
    assert patch(boss, f"reserved-rooms/{staying['id']}", {"adults": 1}).status_code == 200
    act(boss, staying, "check-out")
    first.refresh_from_db(), second.refresh_from_db()
    assert first.left_at < second.left_at


# --------------------------------------------------------------------------
# Check-out
# --------------------------------------------------------------------------
@pytest.mark.parametrize(("charge", "price"), [(False, "100.00"), (True, "300.00")])
def test_leaving_earlier_frees_the_room(boss, hotel, staying, charge, price):
    days_ago(staying, 1)
    assert free(boss, hotel, 0, 2) == 1
    left = act(boss, staying, "check-out", {"charge_unused": charge}).json()
    assert (left["status"], left["departure"], left["price"]) == ("checked_out", day(0), price)
    assert sum(float(night["amount"]) for night in left["nights"]) == float(price)
    assert free(boss, hotel, 0, 2) == 2
    assert boss.get(f"{API}guests/?state=left").json()["count"] == 2


def test_unpaid_amount_does_not_stop_the_check_out(boss, staying):
    assert act(boss, staying, "check-out").status_code == 200
    reservation = boss.get(f"{API}reservations/{staying['reservation']}/").json()
    assert reservation["balance"] == "100.00"


def test_undo_check_out(boss, book, rooms, staying):
    act(boss, staying, "check-out")
    back = act(boss, staying, "undo-check-out").json()
    assert (back["status"], back["room_stays"][0]["end"]) == ("checked_in", None)
    assert Guest.objects.filter(left_at=None).count() == 2
    act(boss, staying, "check-out")
    ReservedRoom.objects.update(checked_out_at=timezone.now() - timedelta(days=1))
    assert code(act(boss, staying, "undo-check-out")) == "too_late"


def test_rights(boss, hotel, arriving, make_manager):
    reader = client_for(make_manager("r@example.com", properties=[hotel], codes=["reservations.view"]))
    assert reader.get(f"{API}guests/").status_code == 403
    assert act(reader, arriving, "check-in").status_code == 403


# --------------------------------------------------------------------------
# Privacy
# --------------------------------------------------------------------------
@pytest.mark.parametrize("way", ["cancel", "no-show", "delete"])
def test_guests_who_never_came_are_forgotten(boss, arriving, way):
    post(boss, "guests", person(arriving))
    if way == "cancel":
        act(boss, arriving, "cancel")
    elif way == "no-show":
        yesterday = timezone.localdate() - timedelta(days=1)
        ReservedRoom.objects.update(arrival=yesterday)
        assert act(boss, arriving, "no-show").status_code == 200
    else:
        assert boss.delete(f"{API}reservations/{arriving['reservation']}/").status_code == 204
    guest = Guest.all_objects.get()
    assert guest.is_deleted and guest.last_name == "" and guest.personal_number == ""
    assert not Guest.history.exclude(last_name="").exists()


def test_erasing_a_client_keeps_the_register(boss, arriving, maria, superadmin):
    names = {"first_name": "Мария", "last_name": "Иванова", "sex": "F", "birth_date": "1980-12-05"}
    room = patch(boss, f"reserved-rooms/{arriving['id']}", {"adults": 1}).json()
    data = person(room, **names, personal_number=WOMAN, client=str(maria.public_id))
    response = post(boss, "guests", data)
    assert response.status_code == 201, response.json()
    act(boss, room, "check-in")
    act(boss, room, "check-out")
    admin = client_for(superadmin)
    exported = admin.post(f"{API}clients/{maria.public_id}/export-data/").json()
    assert WOMAN in str(exported)
    assert admin.post(f"{API}clients/{maria.public_id}/anonymize/").status_code == 200
    guest = Guest.objects.get()
    assert guest.client is None and guest.last_name == "Иванова"
