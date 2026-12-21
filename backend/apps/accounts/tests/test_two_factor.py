import pytest
from django.db import connection

from apps.accounts import services, two_factor
from apps.accounts.models import Role, TwoFactorDevice
from apps.audit.models import AuditEvent, AuditEventType
from conftest import STRONG_PASSWORD, BrowserClient

pytestmark = pytest.mark.django_db

URL = "/api/v1/auth/two-factor/"
LOGIN = "/api/v1/auth/login/"
ME = "/api/v1/auth/me/"


@pytest.fixture
def clock(monkeypatch):
    """The time step that the server sees; ``clock.step += 1`` is 30 seconds later."""

    class Clock:
        step = 1_000_000

    monkeypatch.setattr(two_factor, "current_step", lambda: Clock.step)
    return Clock


def turn_on(browser, clock) -> tuple[str, list[str]]:
    """For the logged-in user. Returns the secret and the recovery codes."""
    setup = browser.post(f"{URL}setup/", {"password": STRONG_PASSWORD}, format="json")
    assert setup.status_code == 200, setup.json()
    secret = setup.json()["secret"]
    code = two_factor.code_for(secret, clock.step)
    confirmed = browser.post(f"{URL}confirm/", {"code": code}, format="json")
    assert confirmed.status_code == 200, confirmed.json()
    clock.step += 1
    return secret, confirmed.json()["recovery_codes"]


def log_in(code=None, email="ivan@example.com", password=STRONG_PASSWORD):
    client = BrowserClient()
    client.fetch_csrf()
    data = {"email": email, "password": password}
    if code is not None:
        data["code"] = code
    return client, client.post(LOGIN, data, format="json")


def error_of(response):
    return response.json()["error"]["code"]


@pytest.fixture
def protected(browser, make_user, clock):
    user = make_user()
    browser.login_as(user.email)
    secret, recovery_codes = turn_on(browser, clock)
    return user, secret, recovery_codes


def test_codes_match_the_examples_of_the_standard():
    """RFC 6238, appendix B, the last six digits."""
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    expected = {59: "287082", 1111111109: "081804", 1234567890: "005924", 20000000000: "353130"}
    assert {seconds: two_factor.code_for(secret, seconds // 30) for seconds in expected} == expected


def test_setup_protects_nothing_until_it_is_confirmed(browser, make_user, clock):
    browser.login_as(make_user().email)
    setup = browser.post(f"{URL}setup/", {"password": STRONG_PASSWORD}, format="json").json()

    assert "<svg" in setup["qr_code"]
    assert log_in()[1].status_code == 200
    wrong = browser.post(f"{URL}confirm/", {"code": "abcdef"}, format="json")
    assert error_of(wrong) == "invalid_two_factor_code"
    assert browser.get(URL).json() == {"enabled": False, "required": False, "recovery_codes_left": 0}


def test_setup_needs_the_password(browser, make_user):
    browser.login_as(make_user().email)
    response = browser.post(f"{URL}setup/", {"password": "wrong"}, format="json")
    assert error_of(response) == "wrong_current_password"


def test_setup_cannot_replace_a_confirmed_phone(browser, protected):
    response = browser.post(f"{URL}setup/", {"password": STRONG_PASSWORD}, format="json")
    assert error_of(response) == "two_factor_already_on"


def test_login_asks_for_the_code_only_after_the_right_password(protected, clock):
    _user, secret, _codes = protected

    client, response = log_in()
    assert error_of(response) == "two_factor_required"
    assert client.get(ME).status_code == 403
    assert error_of(log_in(password="wrong")[1]) == "invalid_credentials"

    client, response = log_in(two_factor.code_for(secret, clock.step))
    assert response.status_code == 200
    assert client.get(ME).json()["has_two_factor"] is True
    event = AuditEvent.objects.filter(event_type=AuditEventType.LOGIN_SUCCEEDED).first()
    assert event.data == {"second_step": "app"}


def test_a_code_works_once_and_not_for_long(protected, clock):
    _user, secret, _codes = protected
    code = two_factor.code_for(secret, clock.step)

    assert log_in(code)[1].status_code == 200
    assert error_of(log_in(code)[1]) == "invalid_two_factor_code"
    clock.step += 10
    assert error_of(log_in(two_factor.code_for(secret, clock.step - 2))[1]) == "invalid_two_factor_code"
    assert log_in(two_factor.code_for(secret, clock.step - 1))[1].status_code == 200


def test_wrong_codes_lock_the_account(protected, clock, settings):
    user, secret, _codes = protected
    for _attempt in range(settings.LOGIN_MAX_ATTEMPTS):
        log_in()  # the right password alone must not start the count again
        assert error_of(log_in("abcdef")[1]) == "invalid_two_factor_code"

    user.refresh_from_db()
    assert user.is_locked
    assert error_of(log_in(two_factor.code_for(secret, clock.step))[1]) == "invalid_credentials"


def test_a_recovery_code_works_once(browser, protected):
    _user, _secret, codes = protected
    assert len(set(codes)) == 10

    assert log_in(codes[0].upper())[1].status_code == 200
    assert error_of(log_in(codes[0])[1]) == "invalid_two_factor_code"
    assert browser.get(URL).json()["recovery_codes_left"] == 9


def test_the_database_holds_no_usable_secret(protected):
    _user, secret, codes = protected
    with connection.cursor() as cursor:
        cursor.execute("SELECT secret FROM accounts_twofactordevice")
        stored = cursor.fetchone()[0]
        cursor.execute("SELECT code_hash FROM accounts_twofactorrecoverycode")
        hashes = {row[0] for row in cursor.fetchall()}
    assert secret not in stored
    assert not hashes & {code.replace("-", "") for code in codes}


def test_new_recovery_codes_replace_the_old_ones(browser, protected, clock):
    _user, secret, old = protected
    body = {"password": STRONG_PASSWORD, "code": two_factor.code_for(secret, clock.step)}
    new = browser.post(f"{URL}recovery-codes/", body, format="json").json()["recovery_codes"]

    assert error_of(log_in(old[0])[1]) == "invalid_two_factor_code"
    assert log_in(new[0])[1].status_code == 200


def test_turning_off_needs_the_password_and_a_code(browser, protected, clock):
    user, secret, _codes = protected
    code = two_factor.code_for(secret, clock.step)

    wrong = browser.post(f"{URL}turn-off/", {"password": "wrong", "code": code}, format="json")
    assert error_of(wrong) == "wrong_current_password"
    wrong = browser.post(f"{URL}turn-off/", {"password": STRONG_PASSWORD, "code": "abcdef"}, format="json")
    assert error_of(wrong) == "invalid_two_factor_code"
    done = browser.post(f"{URL}turn-off/", {"password": STRONG_PASSWORD, "code": code}, format="json")
    assert done.status_code == 204
    assert log_in()[1].status_code == 200
    assert AuditEvent.objects.filter(event_type=AuditEventType.TWO_FACTOR_DISABLED, actor=user).exists()


def test_when_required_nothing_works_before_the_setup(browser, make_user, clock, settings):
    settings.TWO_FACTOR_REQUIRED = True
    browser.login_as(make_user().email)

    assert browser.get(ME).json()["must_set_up_two_factor"] is True
    blocked = browser.get("/api/v1/users/")
    assert blocked.status_code == 403
    assert error_of(blocked) == "two_factor_setup_required"

    turn_on(browser, clock)
    assert browser.get(ME).json()["must_set_up_two_factor"] is False
    assert error_of(browser.get("/api/v1/users/")) == "permission_denied"


def test_when_required_it_cannot_be_turned_off(browser, protected, clock, settings):
    settings.TWO_FACTOR_REQUIRED = True
    _user, secret, _codes = protected
    body = {"password": STRONG_PASSWORD, "code": two_factor.code_for(secret, clock.step)}
    assert error_of(browser.post(f"{URL}turn-off/", body, format="json")) == "two_factor_is_required"


def test_an_administrator_removes_it_for_a_lost_phone(protected, make_user):
    user, _secret, _codes = protected
    admin = make_user(email="admin@example.com")
    admin.roles.add(Role.objects.create(name="Admins", permissions=["users.view", "users.manage"]))
    client, _response = log_in(email=admin.email)

    assert client.get(f"/api/v1/users/{user.public_id}/").json()["has_two_factor"] is True
    response = client.post(f"/api/v1/users/{user.public_id}/reset-two-factor/")

    assert response.status_code == 204
    assert log_in()[1].status_code == 200
    event = AuditEvent.objects.get(event_type=AuditEventType.TWO_FACTOR_RESET)
    assert event.actor == admin


def test_an_administrator_cannot_remove_their_own_or_the_superadmins(
    browser, clock, django_user_model, make_user
):
    boss = django_user_model.objects.create_superuser(
        "boss@example.com", STRONG_PASSWORD, first_name="B", last_name="B"
    )
    admin = make_user(email="admin@example.com")
    admin.roles.add(Role.objects.create(name="Admins", permissions=["users.view", "users.manage"]))
    browser.login_as(admin.email)

    for user, code in ((admin, "cannot_change_self"), (boss, "superadmin_protected")):
        response = browser.post(f"/api/v1/users/{user.public_id}/reset-two-factor/")
        assert error_of(response) == code


def test_the_code_of_the_dba_also_replaces_a_lost_phone(browser, clock, django_user_model):
    boss = django_user_model.objects.create_superuser(
        "boss@example.com", STRONG_PASSWORD, first_name="B", last_name="B"
    )
    browser.login_as(boss.email)
    turn_on(browser, clock)

    services.recover_superadmin(None, code=services.issue_recovery_code(), new_password="Another-Rila-2027!")

    assert not TwoFactorDevice.objects.exists()
    assert log_in(email=boss.email, password="Another-Rila-2027!")[1].status_code == 200


def test_the_technical_admin_has_no_login_of_its_own(client):
    response = client.get("/admin/login/?next=/admin/")
    assert response.status_code == 302
    assert response.url == "/login"
