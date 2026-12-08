import pytest

pytestmark = pytest.mark.django_db


def test_health_is_public_and_checks_database(client):
    response = client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
