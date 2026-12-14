from datetime import date, timedelta

import pytest

from apps.conftest import client_for
from apps.organizations.models import PropertyOperator

pytestmark = pytest.mark.django_db

PROPERTIES = "/api/v1/properties/"
OPERATORS = "/api/v1/property-operators/"
BUILDINGS = "/api/v1/buildings/"
OUTLETS = "/api/v1/outlets/"


def details(response) -> dict:
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


def code(response) -> str:
    return response.json()["error"]["code"]


def operate(client, hotel, company, activity="accommodation", start="2026-01-01", end=None):
    return client.post(
        OPERATORS,
        {
            "property": str(hotel.public_id),
            "company": str(company.public_id),
            "activity": activity,
            "valid_from": start,
            "valid_to": end,
        },
        format="json",
    )


def test_create_hotel(boss):
    response = boss.post(
        PROPERTIES, {"name": "Рила", "stars": 4, "city": "Боровец", "check_in_time": "15:00"}, format="json"
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["property_type"], body["check_in_time"], body["check_out_time"]) == (
        "hotel",
        "15:00:00",
        "12:00:00",
    )
    assert details(boss.post(PROPERTIES, {"name": "рила"}, format="json")).keys() == {"name"}
    assert details(boss.post(PROPERTIES, {"name": "X", "stars": 6}, format="json")).keys() == {"stars"}


def test_two_companies_run_different_activities(boss, hotel, alpha, beta):
    assert operate(boss, hotel, alpha, "accommodation").status_code == 201
    assert operate(boss, hotel, beta, "spa").status_code == 201
    listed = boss.get(OPERATORS, {"property": str(hotel.public_id)}).json()["results"]
    assert {(o["company_name"], o["activity"]) for o in listed} == {
        ("Alpha", "accommodation"),
        ("Beta", "spa"),
    }


def test_one_company_per_activity_at_a_time(boss, hotel, other_hotel, alpha, beta):
    operate(boss, hotel, alpha, start="2026-01-01", end="2026-06-30")
    assert details(operate(boss, hotel, beta, start="2026-06-30")).keys() == {"valid_from"}
    assert details(operate(boss, hotel, beta, start="2025-01-01", end="2026-01-01")).keys() == {"valid_from"}
    assert operate(boss, hotel, beta, start="2026-07-01").status_code == 201
    assert operate(boss, hotel, beta, start="2025-01-01", end="2025-12-31").status_code == 201
    assert operate(boss, other_hotel, beta).status_code == 201
    assert details(operate(boss, hotel, alpha, "spa", "2026-02-01", "2026-01-01")).keys() == {"valid_to"}


def test_operator_restore_checks_the_period(boss, hotel, alpha, beta):
    url = f"{OPERATORS}{operate(boss, hotel, alpha).json()['id']}/"
    boss.delete(url)
    operate(boss, hotel, beta)
    assert details(boss.post(f"{url}restore/")).keys() == {"valid_from"}


def test_building_names_are_unique_per_hotel(boss, hotel, other_hotel):
    def add(where, name="Корпус А"):
        return boss.post(BUILDINGS, {"property": str(where.public_id), "name": name}, format="json")

    assert add(hotel).status_code == 201
    assert details(add(hotel, "корпус а")).keys() == {"name"}
    assert add(other_hotel).status_code == 201


def test_outlet_company_must_work_in_the_hotel(boss, hotel, alpha, beta):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    operator = operate(boss, hotel, alpha).json()
    operate(boss, hotel, beta, "spa", end=yesterday)

    def add(company):
        return boss.post(
            OUTLETS,
            {
                "property": str(hotel.public_id),
                "company": str(company.public_id),
                "name": "Рецепция",
                "outlet_type": "reception",
            },
            format="json",
        )

    assert details(add(beta)).keys() == {"company"}  # no longer works here
    outlet = add(alpha)
    assert outlet.status_code == 201, outlet.json()

    url = f"{OPERATORS}{operator['id']}/"
    assert code(boss.delete(url)) == "operator_has_outlets"
    boss.delete(f"{OUTLETS}{outlet.json()['id']}/")
    assert boss.delete(url).status_code == 204


def test_hotel_history_shows_names_of_related_records(boss, hotel, alpha, beta):
    url = f"{OPERATORS}{operate(boss, hotel, alpha).json()['id']}/"
    boss.patch(url, {"company": str(beta.public_id)}, format="json")
    changes = boss.get(f"{url}history/").json()[0]["changes"]
    assert changes == [{"field": "company", "old": "Alpha", "new": "Beta"}]


def test_limited_user_works_only_with_own_hotels(make_manager, hotel, other_hotel, alpha):
    PropertyOperator.objects.create(
        property=other_hotel, company=alpha, activity="spa", valid_from=date(2026, 1, 1)
    )
    client = client_for(make_manager(properties=[hotel], companies=[alpha]))

    assert [p["name"] for p in client.get(PROPERTIES).json()["results"]] == ["Hotel Rila"]
    assert client.get(OPERATORS).json()["count"] == 0
    assert client.delete(f"{PROPERTIES}{other_hotel.public_id}/").status_code == 404
    assert details(operate(client, other_hotel, alpha)).keys() == {"property"}
    assert operate(client, hotel, alpha).status_code == 201
    assert code(client.post(PROPERTIES, {"name": "New"}, format="json")) == "full_access_required"
