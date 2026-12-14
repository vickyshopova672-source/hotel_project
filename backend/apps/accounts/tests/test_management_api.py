import pytest
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import Role, User
from apps.audit.models import AuditEvent, AuditEventType
from conftest import STRONG_PASSWORD

pytestmark = pytest.mark.django_db

USERS = "/api/v1/users/"
ROLES = "/api/v1/roles/"


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_login(user)
    return client


def error_code(response) -> str:
    return response.json()["error"]["code"]


@pytest.fixture
def superadmin():
    return services.create_superadmin(
        email="boss@example.com", first_name="Boss", last_name="Hotel", password=STRONG_PASSWORD
    )


@pytest.fixture
def boss(superadmin):
    return client_for(superadmin)


@pytest.fixture
def user_admin(make_user):
    """Manages users and may see roles, but cannot manage roles or read the audit."""
    role = Role.objects.create(name="User admin", permissions=["users.view", "users.manage", "roles.view"])
    user = make_user("manager@example.com", first_name="Maria")
    user.roles.add(role)
    return user


def user_payload(**overrides):
    return {
        "email": "New@Example.com",
        "first_name": "Nova",
        "last_name": "Ivanova",
        "password": "Temporary-Pass-123",
        **overrides,
    }


# --------------------------------------------------------------------------
# Access
# --------------------------------------------------------------------------
@pytest.mark.parametrize("url", [USERS, ROLES, "/api/v1/audit-events/"])
def test_module_permissions_are_enforced(url, make_user):
    assert APIClient().get(url).status_code == 403
    response = client_for(make_user()).get(url)
    assert response.status_code == 403
    assert error_code(response) == "permission_denied"


def test_view_permission_does_not_allow_changes(make_user):
    viewer = make_user("viewer@example.com")
    viewer.roles.add(Role.objects.create(name="Viewer", permissions=["users.view"]))
    client = client_for(viewer)

    assert client.get(USERS).status_code == 200
    assert client.post(USERS, user_payload(), format="json").status_code == 403
    assert client.delete(f"{USERS}{viewer.public_id}/").status_code == 403


def test_me_lists_effective_permissions(user_admin, boss):
    me = "/api/v1/auth/me/"
    assert client_for(user_admin).get(me).json()["permissions"] == [
        "roles.view",
        "users.manage",
        "users.view",
    ]
    assert "audit.view" in boss.get(me).json()["permissions"]


def test_deleted_role_and_unknown_codes_grant_nothing(make_user):
    user = make_user()
    role = Role.objects.create(name="Old", permissions=["users.view", "removed.module"])
    user.roles.add(role)
    assert User.objects.get(pk=user.pk).permission_codes == {"users.view"}

    Role.all_objects.filter(pk=role.pk).update(deleted_marker=role.pk)
    assert User.objects.get(pk=user.pk).permission_codes == frozenset()


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------
def test_create_user_with_role(boss, superadmin):
    role = Role.objects.create(name="Reception", permissions=[])

    response = boss.post(USERS, user_payload(role_ids=[str(role.public_id)]), format="json")

    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["email"] == "new@example.com"
    assert body["must_change_password"] is True
    assert body["roles"] == [{"id": str(role.public_id), "name": "Reception"}]
    assert "password" not in body
    user = User.objects.get(email="new@example.com")
    assert user.check_password("Temporary-Pass-123")
    assert user.created_by == superadmin
    event = AuditEvent.objects.get(event_type=AuditEventType.USER_ROLES_CHANGED)
    assert event.data["added"] == ["Reception"]


def test_create_user_validation_is_reported_per_field_in_bulgarian(boss, make_user):
    make_user("taken@example.com")

    duplicate = boss.post(USERS, user_payload(email="TAKEN@example.com"), format="json")
    weak = boss.post(USERS, user_payload(password="12345678"), format="json")

    assert duplicate.status_code == weak.status_code == 400
    assert duplicate.json()["error"]["details"] == {"email": ["Тази стойност вече се използва."]}
    assert "password" in weak.json()["error"]["details"]


def test_list_search_filter_and_order(boss, make_user):
    make_user("anna@example.com", first_name="Anna", last_name="Zlateva")
    make_user("petar@example.com", first_name="Petar", last_name="Angelov", is_active=False)

    assert [u["email"] for u in boss.get(USERS, {"search": "zlat"}).json()["results"]] == ["anna@example.com"]
    assert boss.get(USERS, {"is_active": "false"}).json()["count"] == 1
    names = [u["last_name"] for u in boss.get(USERS, {"ordering": "last_name"}).json()["results"]]
    assert names == sorted(names)
    assert len(boss.get(USERS, {"page_size": 1}).json()["results"]) == 1


def test_deactivated_user_loses_the_session(boss, make_user):
    user = make_user()
    session = client_for(user)
    assert session.get("/api/v1/auth/me/").status_code == 200

    response = boss.patch(f"{USERS}{user.public_id}/", {"is_active": False}, format="json")

    assert response.status_code == 200
    assert session.get("/api/v1/auth/me/").status_code == 403


def test_delete_restore_and_deleted_list(boss, make_user):
    user = make_user()
    url = f"{USERS}{user.public_id}/"

    assert boss.delete(url).status_code == 204
    assert boss.get(USERS, {"search": user.email}).json()["count"] == 0
    assert boss.get(USERS, {"deleted": "true"}).json()["results"][0]["is_deleted"] is True
    assert boss.patch(url, {"first_name": "X"}, format="json").status_code == 404

    assert boss.post(f"{url}restore/").status_code == 200
    assert User.objects.filter(pk=user.pk).exists()


def test_deleted_records_are_hidden_from_viewers(boss, make_user):
    user = make_user()
    boss.delete(f"{USERS}{user.public_id}/")
    viewer = make_user("viewer@example.com")
    viewer.roles.add(Role.objects.create(name="Viewer", permissions=["users.view"]))
    client = client_for(viewer)

    assert client.get(USERS, {"deleted": "true"}).json()["count"] == 0
    assert client.get(f"{USERS}{user.public_id}/").status_code == 404
    assert client.get(f"{USERS}{user.public_id}/history/").status_code == 404


def test_history_shows_who_changed_what(boss, make_user):
    user = make_user()
    url = f"{USERS}{user.public_id}/"
    boss.patch(url, {"first_name": "Georgi"}, format="json")
    boss.delete(url)
    boss.post(f"{url}restore/")

    entries = boss.get(f"{url}history/").json()

    assert [e["type"] for e in entries] == ["restored", "deleted", "changed", "created"]
    assert entries[2]["user"] == "Boss Hotel"
    assert entries[2]["changes"] == [{"field": "first_name", "old": "Ivan", "new": "Georgi"}]
    assert "password" not in str(entries)


def test_reset_password_forces_change_and_unlocks(boss, make_user):
    user = make_user()
    session = client_for(user)
    User.objects.filter(pk=user.pk).update(failed_login_attempts=3)

    response = boss.post(
        f"{USERS}{user.public_id}/reset-password/", {"password": "Another-Temp-456"}, format="json"
    )

    assert response.status_code == 204
    user.refresh_from_db()
    assert user.check_password("Another-Temp-456")
    assert user.must_change_password and user.failed_login_attempts == 0
    assert session.get("/api/v1/auth/me/").status_code == 403
    assert AuditEvent.objects.filter(event_type=AuditEventType.PASSWORD_RESET).count() == 1


# --------------------------------------------------------------------------
# Privilege escalation
# --------------------------------------------------------------------------
def test_cannot_assign_a_role_stronger_than_own(user_admin):
    strong = Role.objects.create(name="Auditor", permissions=["audit.view"])
    client = client_for(user_admin)

    response = client.post(USERS, user_payload(role_ids=[str(strong.public_id)]), format="json")

    assert response.status_code == 403
    assert error_code(response) == "insufficient_privileges"
    assert not User.all_objects.filter(email="new@example.com").exists()  # rolled back
    assignable = client.get(f"{USERS}assignable-roles/").json()
    assert [r["name"] for r in assignable] == ["User admin"]


def test_cannot_touch_a_stronger_user(user_admin, make_user):
    target = make_user("auditor@example.com")
    target.roles.add(Role.objects.create(name="Auditor", permissions=["audit.view"]))
    client = client_for(user_admin)
    url = f"{USERS}{target.public_id}/"

    assert client.patch(url, {"email": "mine@example.com"}, format="json").status_code == 403
    assert client.delete(url).status_code == 403
    assert client.post(f"{url}unlock/").status_code == 403
    assert (
        client.post(f"{url}reset-password/", {"password": "Another-Temp-456"}, format="json").status_code
        == 403
    )


def test_superadmin_account_is_protected(user_admin, superadmin, boss):
    url = f"{USERS}{superadmin.public_id}/"
    client = client_for(user_admin)

    assert error_code(client.patch(url, {"email": "x@example.com"}, format="json")) == "superadmin_protected"
    assert (
        client.post(f"{url}reset-password/", {"password": "Another-Temp-456"}, format="json").status_code
        == 403
    )
    assert client.delete(url).status_code == 403
    # Not even the superadmin can remove or disable the superadmin.
    assert boss.delete(url).status_code == 403
    assert boss.patch(url, {"is_active": False}, format="json").status_code == 403
    assert boss.patch(url, {"first_name": "Bossy"}, format="json").status_code == 200


def test_cannot_change_own_roles_or_status(user_admin):
    url = f"{USERS}{user_admin.public_id}/"
    client = client_for(user_admin)

    for payload in ({"role_ids": []}, {"is_active": False}):
        assert error_code(client.patch(url, payload, format="json")) == "cannot_change_self"
    assert error_code(client.delete(url)) == "cannot_change_self"


def test_role_manager_cannot_grant_more_than_own(make_user):
    manager = make_user()
    own = Role.objects.create(name="Role admin", permissions=["roles.view", "roles.manage"])
    manager.roles.add(own)
    strong = Role.objects.create(name="Auditor", permissions=["audit.view"])
    client = client_for(manager)

    create = client.post(ROLES, {"name": "X", "permissions": ["audit.view"]}, format="json")
    extend = client.patch(
        f"{ROLES}{own.public_id}/", {"permissions": ["roles.manage", "users.manage"]}, format="json"
    )
    weaken = client.patch(f"{ROLES}{strong.public_id}/", {"permissions": []}, format="json")

    assert [r.status_code for r in (create, extend, weaken)] == [403, 403, 403]
    assert client.delete(f"{ROLES}{strong.public_id}/").status_code == 403


# --------------------------------------------------------------------------
# Roles
# --------------------------------------------------------------------------
def test_role_crud(boss):
    created = boss.post(ROLES, {"name": "Reception", "permissions": ["users.manage"]}, format="json")
    assert created.status_code == 201, created.json()
    assert created.json()["permissions"] == ["users.manage", "users.view"]  # manage implies view

    url = f"{ROLES}{created.json()['id']}/"
    updated = boss.patch(url, {"permissions": ["roles.view"]}, format="json")
    assert updated.json()["permissions"] == ["roles.view"]
    event = AuditEvent.objects.get(event_type=AuditEventType.ROLE_PERMISSIONS_CHANGED)
    assert event.data["added"] == ["roles.view"]
    assert event.data["removed"] == ["users.manage", "users.view"]

    duplicate = boss.post(ROLES, {"name": "RECEPTION", "permissions": []}, format="json")
    assert duplicate.json()["error"]["details"].keys() == {"name"}
    unknown = boss.post(ROLES, {"name": "Y", "permissions": ["nope.view"]}, format="json")
    assert unknown.json()["error"]["details"].keys() == {"permissions"}


def test_role_in_use_cannot_be_deleted(boss, make_user):
    user = make_user()
    role = Role.objects.create(name="Reception", permissions=[])
    user.roles.add(role)
    url = f"{ROLES}{role.public_id}/"

    assert boss.get(url).json()["user_count"] == 1
    assert error_code(boss.delete(url)) == "role_in_use"

    boss.delete(f"{USERS}{user.public_id}/")
    assert boss.get(url).json()["user_count"] == 0
    assert boss.delete(url).status_code == 204


def test_permission_catalogue(boss):
    catalogue = {m["module"]: m["permissions"] for m in boss.get(f"{ROLES}permissions/").json()}
    assert catalogue["users"] == ["users.view", "users.manage"]
    assert catalogue["audit"] == ["audit.view"]
