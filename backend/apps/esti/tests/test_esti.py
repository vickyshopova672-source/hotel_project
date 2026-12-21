import csv
import io
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.conftest import client_for
from apps.esti.file_format import COLUMNS
from apps.esti.models import EstiFile, EstiRow
from apps.organizations.models import Property
from apps.reservations.models import Guest, ReservedRoom
from apps.reservations.retention import anonymize_expired_guests
from apps.reservations.tests.conftest import book, double, maria, plan, rooms  # noqa: F401
from apps.reservations.tests.helpers import API, code, day, errors, patch, post
from apps.reservations.tests.test_guests import MAN, act, arriving, foreigner, person, staying  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def url(hotel):
    return f"esti/hotels/{hotel.public_id}"


@pytest.fixture
def ready(boss, url):
    data = {"unique_number": "BG-123", "start_on": day(0)}
    assert patch(boss, url, data).status_code == 200


def state(client, url):
    response = client.get(f"{API}{url}/")
    assert response.status_code == 200, response.json()
    return response.json()


def kinds(client, url):
    return [(change["name"], change["kind"]) for change in state(client, url)["changes"]]


def submit(client, url, answer="accept"):
    """Make a file, read it and answer for ESTI."""
    file = post(client, f"{url}/create-file")
    assert file.status_code == 201, file.json()
    content = download(client, file.json())
    if answer:
        assert post(client, f"esti/files/{file.json()['id']}/{answer}").status_code == 200
    return content


def download(client, file):
    response = client.get(f"{API}esti/files/{file['id']}/download/")
    assert response.status_code == 200, response.json()
    assert response["Cache-Control"] == "private, no-store"
    return list(csv.DictReader(io.StringIO(response.content.decode()), delimiter=";"))


def guest_of(name):
    return Guest.all_objects.get(last_name=name)


def test_the_file_follows_the_description_of_the_ministry(boss, staying, ready, url, hotel):  # noqa: F811
    file = post(boss, f"{url}/create-file").json()
    assert (file["new_count"], file["changed_count"], file["cancelled_count"]) == (2, 0, 0)
    assert file["created_by"] == "Boss Hotel"
    raw = boss.get(f"{API}esti/files/{file['id']}/download/").content
    assert raw.decode().split("\r\n")[0] == ";".join(COLUMNS)

    bulgarian, german = download(boss, file)
    guest = guest_of("Петров")
    arrived = timezone.localtime(guest.arrived_at).strftime("%d.%m.%Y %H:%M")
    leaves = (timezone.localdate() + timedelta(days=3)).strftime("%d.%m.%Y")
    assert bulgarian == {
        "AccomodationPlaceUin": "BG-123",
        "AccomodationRegisterUin": str(guest.public_id),
        "RegistrationDate": arrived,
        "IdentityNumber": MAN,
        "FirstName": "Иван",
        "MiddleName": "",
        "LastName": "Петров",
        "BirthDate": "02.01.1975",
        "GenderTypeCode": "M",
        "IdentityDocumentTypeCode": "ICA",
        "IdentityDocumentNumber": "641234567",
        "IdentityDocumentCountryCode": "BG",
        "Floor": "1",
        "Room": "101",
        "CheckInDate": arrived,
        "CheckOutDate": f"{leaves} {hotel.check_out_time:%H:%M}",
        "TouristPackage": "",
        "AvgNightPrice": "",
        "RegistrationTypeCode": "NEW",
    }
    assert (german["IdentityNumber"], german["IdentityDocumentNumber"]) == ("", "C01X00T47")


def test_only_the_differences_are_submitted(boss, staying, ready, url, rooms):  # noqa: F811
    first = submit(boss, url)
    assert kinds(boss, url) == []
    assert code(post(boss, f"{url}/create-file")) == "nothing_to_submit"

    guest = guest_of("Schmidt")
    assert patch(boss, f"guests/{guest.public_id}", {"first_name": "Hanna"}).status_code == 200
    assert kinds(boss, url) == [("Hanna Schmidt", "UPD")]
    (changed,) = submit(boss, url)
    assert changed["AccomodationRegisterUin"] == first[1]["AccomodationRegisterUin"]
    assert (changed["FirstName"], changed["RegistrationTypeCode"]) == ("Hanna", "UPD")

    # Another room concerns both.
    assert act(boss, staying, "move", {"room": str(rooms[1].public_id)}).status_code == 200
    assert [row["Room"] for row in submit(boss, url)] == ["102", "102"]
    # Leaving today instead of after three days.
    assert act(boss, staying, "check-out", {}).status_code == 200
    assert {kind for _name, kind in kinds(boss, url)} == {"UPD"}
    assert len(submit(boss, url)) == 2
    assert kinds(boss, url) == []


def test_leaving_on_the_planned_day_is_not_a_change(boss, staying, ready, url):  # noqa: F811
    today = timezone.localdate()
    ReservedRoom.objects.update(arrival=today - timedelta(days=1), departure=today)
    submit(boss, url)
    Guest.objects.get(last_name="Петров").save()
    guest = Guest.objects.get(last_name="Петров")
    guest.left_at = timezone.now()
    guest.save()
    assert kinds(boss, url) == []


def test_a_waiting_file_must_be_answered_first(boss, staying, ready, url):  # noqa: F811
    submit(boss, url, answer=None)
    shown = state(boss, url)
    assert shown["waiting"]["state"] == "waiting" and shown["changes"] == []
    assert code(post(boss, f"{url}/create-file")) == "esti_file_waiting"

    file = f"esti/files/{shown['waiting']['id']}"
    assert post(boss, f"{file}/reject").json()["state"] == "rejected"
    assert not EstiRow.objects.exists()
    assert code(boss.get(f"{API}{file}/download/")) == "erased"
    assert code(post(boss, f"{file}/accept")) == "wrong_status"
    assert [kind for _name, kind in kinds(boss, url)] == ["NEW", "NEW"]


def test_what_changes_while_the_file_waits_is_not_lost(boss, staying, ready, url):  # noqa: F811
    submit(boss, url, answer=None)
    assert patch(boss, f"guests/{guest_of('Schmidt').public_id}", {"last_name": "Braun"}).status_code == 200
    assert post(boss, f"esti/files/{EstiFile.objects.get().public_id}/accept").status_code == 200
    assert kinds(boss, url) == [("Anna Braun", "UPD")]


def test_a_cancelled_check_in_is_cancelled_in_esti(boss, staying, ready, url):  # noqa: F811
    (first, _second) = submit(boss, url)
    assert act(boss, staying, "undo-check-in").status_code == 200
    # The data is erased here, but ESTI must still be told whom it is about.
    assert act(boss, staying, "cancel", {"reason": "Грешка"}).status_code == 200
    assert not Guest.all_objects.exclude(last_name="").exists()
    assert [change["kind"] for change in state(boss, url)["changes"]] == ["DEL", "DEL"]

    rows = submit(boss, url)
    assert rows[0] == {**first, "RegistrationTypeCode": "DEL"}
    assert kinds(boss, url) == []
    assert set(EstiRow.objects.values_list("data", flat=True)) == {""}


def test_a_guest_entered_again_gets_a_new_number(boss, staying, ready, url):  # noqa: F811
    first = submit(boss, url)
    act(boss, staying, "undo-check-in")
    submit(boss, url)
    act(boss, staying, "check-in")
    again = submit(boss, url)
    assert {row["RegistrationTypeCode"] for row in again} == {"NEW"}
    assert not {r["AccomodationRegisterUin"] for r in first} & {r["AccomodationRegisterUin"] for r in again}


def test_guests_without_the_required_data_wait(boss, arriving, ready, url):  # noqa: F811
    without = {"document_type": "", "document_number": "", "document_country": ""}
    post(boss, "guests", person(arriving, personal_number=""))
    post(boss, "guests", foreigner(arriving) | without)
    act(boss, arriving, "check-in")
    missing = {change["name"]: change["missing"] for change in state(boss, url)["changes"]}
    assert missing == {
        "Иван Петров": ["personal_number"],
        "Anna Schmidt": ["document_type", "document_country", "document_number"],
    }
    assert code(post(boss, f"{url}/create-file")) == "nothing_to_submit"
    patch(boss, f"guests/{guest_of('Петров').public_id}", {"personal_number": MAN})
    assert [row["LastName"] for row in submit(boss, url)] == ["Петров"]
    assert kinds(boss, url) == [("Anna Schmidt", "NEW")]


def test_only_guests_after_the_start(boss, staying, url):  # noqa: F811
    assert state(boss, url) == {"settings": None, "waiting": None, "changes": []}
    assert code(post(boss, f"{url}/create-file")) == "esti_not_set_up"
    assert "start_on" in errors(patch(boss, url, {"unique_number": "1"}))
    patch(boss, url, {"unique_number": "1", "start_on": day(1)})
    assert kinds(boss, url) == []
    patch(boss, url, {"start_on": day(0)})
    assert len(kinds(boss, url)) == 2


def test_the_copy_is_encrypted_and_anonymized_with_the_guest(boss, staying, ready, url):  # noqa: F811
    submit(boss, url)
    with connection.cursor() as cursor:
        cursor.execute("SELECT data FROM esti_estirow")
        stored = str(cursor.fetchall())
    assert MAN not in stored and "Schmidt" not in stored
    act(boss, staying, "check-out", {})
    submit(boss, url)
    assert anonymize_expired_guests(timezone.localdate() + timedelta(days=30)) == 2
    assert set(EstiRow.objects.values_list("data", flat=True)) == {""}
    assert kinds(boss, url) == []  # not cancelled in ESTI


def test_rights_and_log(boss, staying, ready, url, hotel, other_hotel, make_manager):  # noqa: F811
    submit(boss, url)
    event = AuditEvent.objects.get(event_type="guests.esti_file_downloaded")
    assert event.data == {"count": 2} and MAN not in str(event.data)
    file = f"{API}esti/files/{EstiFile.objects.get().public_id}/download/"

    codes = ["guests.view", "guests.manage", "guests.documents"]
    clerk = client_for(make_manager("clerk@example.com", properties=[hotel], codes=codes))
    for path in (f"{API}{url}/", f"{API}esti/files/", file):
        assert clerk.get(path).status_code == 403
    elsewhere = client_for(make_manager("far@example.com", properties=[other_hotel], codes=["guests.esti"]))
    assert elsewhere.get(f"{API}{url}/").status_code == elsewhere.get(file).status_code == 404
    assert elsewhere.get(f"{API}esti/files/").json()["count"] == 0
    here = client_for(make_manager("near@example.com", properties=[hotel], codes=["guests.esti"]))
    listed = here.get(f"{API}esti/files/?property={hotel.public_id}").json()["results"]
    assert [item["state"] for item in listed] == ["accepted"]


def test_trial_files_are_cleared(boss, staying, ready, url):  # noqa: F811
    from apps.invoicing.trial_data import clear_trial_data

    submit(boss, url)
    clear_trial_data(keep_clients=False)
    assert not EstiFile.objects.exists() and Property.objects.get().esti.unique_number == "BG-123"
