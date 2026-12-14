import pytest

from apps.accounts.models import User
from apps.audit.models import AuditEvent, AuditEventType
from apps.conftest import client_for
from apps.organizations.access import accessible_companies, accessible_properties
from apps.organizations.models import Company, Property

pytestmark = pytest.mark.django_db


def url(user) -> str:
    return f"/api/v1/user-access/{user.public_id}/"


def payload(*, full=False, employer=None, companies=(), properties=()):
    return {
        "full_access": full,
        "employer": str(employer.public_id) if employer else None,
        "companies": [str(c.public_id) for c in companies],
        "properties": [str(p.public_id) for p in properties],
    }


def code(response) -> str:
    return response.json()["error"]["code"]


def test_new_user_has_access_to_nothing(boss, make_user, alpha, hotel):
    user = make_user()
    assert boss.get(url(user)).json() == payload()
    assert not accessible_companies(user).exists()
    assert not accessible_properties(user).exists()


def test_set_access(boss, make_user, alpha, beta, hotel, other_hotel):
    user = make_user()
    wanted = payload(employer=alpha, companies=[beta], properties=[hotel])

    response = boss.put(url(user), wanted, format="json")

    assert response.status_code == 200, response.json()
    assert response.json() == wanted
    user = User.objects.get(pk=user.pk)
    assert set(accessible_companies(user)) == {alpha, beta}
    assert set(accessible_properties(user)) == {hotel}
    event = AuditEvent.objects.get(event_type=AuditEventType.USER_ACCESS_CHANGED)
    assert event.data == {
        "user": user.email,
        "employer": "Alpha",
        "companies": ["Beta"],
        "properties": ["Hotel Rila"],
    }

    boss.put(url(user), wanted, format="json")  # nothing changed, nothing logged
    assert AuditEvent.objects.filter(event_type=AuditEventType.USER_ACCESS_CHANGED).count() == 1


def test_full_access_includes_future_records(boss, make_user, alpha):
    user = make_user()
    boss.put(url(user), payload(full=True), format="json")
    Company.objects.create(name="New", eik="1")
    Property.objects.create(name="New")
    assert accessible_companies(user).count() == 2
    assert accessible_properties(user).count() == 1


def test_cannot_give_more_than_own_access(make_manager, make_user, alpha, beta, hotel):
    client = client_for(make_manager(employer=alpha, properties=[hotel]))
    user = make_user()

    assert code(client.put(url(user), payload(full=True), format="json")) == "insufficient_access"
    # A company outside the manager's scope does not exist for them.
    assert client.put(url(user), payload(companies=[beta]), format="json").status_code == 400
    assert (
        client.put(url(user), payload(employer=alpha, properties=[hotel]), format="json").status_code == 200
    )


def test_cannot_manage_a_user_with_wider_access(make_manager, alpha, hotel):
    """Otherwise a reset password would open the other user's hotels."""
    client = client_for(make_manager(employer=alpha))
    wider = make_manager("wider@example.com", employer=alpha, properties=[hotel], codes=[])

    reset = client.post(
        f"/api/v1/users/{wider.public_id}/reset-password/", {"password": "Another-Temp-456"}, format="json"
    )
    assert code(reset) == "insufficient_access"
    assert code(client.put(url(wider), payload(), format="json")) == "insufficient_access"


def test_cannot_change_own_or_superadmin_access(make_manager, superadmin, alpha):
    manager = make_manager(employer=alpha)
    client = client_for(manager)
    assert code(client.put(url(manager), payload(), format="json")) == "cannot_change_self"
    assert code(client.put(url(superadmin), payload(), format="json")) == "superadmin_protected"


def test_needs_permission_to_manage_users(make_manager, make_user):
    client = client_for(make_manager(full_access=True, codes=["users.view"]))
    user = make_user()
    assert client.get(url(user)).status_code == 200
    assert client.put(url(user), payload(), format="json").status_code == 403
