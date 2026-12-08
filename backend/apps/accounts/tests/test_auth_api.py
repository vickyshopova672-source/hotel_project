from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import User
from apps.audit.models import AuditEvent, AuditEventType
from conftest import STRONG_PASSWORD, BrowserClient

pytestmark = pytest.mark.django_db

ME = "/api/v1/auth/me/"
LOGIN = "/api/v1/auth/login/"
LOGOUT = "/api/v1/auth/logout/"
CHANGE_PASSWORD = "/api/v1/auth/change-password/"


def events(event_type):
    return AuditEvent.objects.filter(event_type=event_type)


def test_me_requires_login(browser):
    response = browser.get(ME)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_authenticated"


def test_login_and_me(browser, make_user):
    user = make_user()

    response = browser.login_as("IVAN@example.com")

    assert response.status_code == 200, response.json()
    assert response.json()["email"] == user.email
    assert response.json()["id"] == str(user.public_id)
    assert browser.get(ME).json()["email"] == user.email
    assert events(AuditEventType.LOGIN_SUCCEEDED).filter(actor=user).count() == 1


def test_login_requires_csrf_token(make_user):
    make_user()
    client = BrowserClient()  # no csrf cookie fetched
    response = client.post(LOGIN, {"email": "ivan@example.com", "password": STRONG_PASSWORD}, format="json")
    assert response.status_code == 403


def test_wrong_password_and_unknown_user_give_the_same_error(browser, make_user):
    make_user()

    wrong_password = browser.login_as("ivan@example.com", "nope")
    unknown_user = browser.login_as("ghost@example.com", "nope")

    assert wrong_password.status_code == unknown_user.status_code == 400
    assert wrong_password.json() == unknown_user.json()
    assert wrong_password.json()["error"]["code"] == "invalid_credentials"
    assert events(AuditEventType.LOGIN_FAILED).count() == 2
    assert events(AuditEventType.LOGIN_FAILED).filter(actor_email="ghost@example.com").exists()


def test_account_locks_after_max_attempts(browser, make_user, settings):
    settings.LOGIN_MAX_ATTEMPTS = 3
    user = make_user()

    for _ in range(3):
        browser.login_as(user.email, "wrong")

    user.refresh_from_db()
    assert user.is_locked
    assert events(AuditEventType.ACCOUNT_LOCKED).filter(actor=user).count() == 1
    # Even the right password is refused while locked, with the same generic error.
    response = browser.login_as(user.email)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_lock_expires(browser, make_user):
    user = make_user()
    User.objects.filter(pk=user.pk).update(locked_until=timezone.now() - timedelta(seconds=1))

    assert browser.login_as(user.email).status_code == 200


def test_successful_login_resets_failed_attempts(browser, make_user):
    user = make_user()
    browser.login_as(user.email, "wrong")
    browser.login_as(user.email)

    user.refresh_from_db()
    assert user.failed_login_attempts == 0


def test_logout(browser, make_user):
    make_user()
    browser.login_as("ivan@example.com")

    assert browser.post(LOGOUT).status_code == 204
    assert browser.get(ME).status_code == 403
    assert events(AuditEventType.LOGOUT).count() == 1


def test_change_password(browser, make_user):
    user = make_user()
    browser.login_as(user.email)
    other_session = BrowserClient()
    other_session.login_as(user.email)

    response = browser.post(
        CHANGE_PASSWORD,
        {"current_password": STRONG_PASSWORD, "new_password": "Pirin-Mountain-Lake-77"},
        format="json",
    )

    assert response.status_code == 204, response.json()
    assert browser.get(ME).status_code == 200  # this session stays
    assert other_session.get(ME).status_code == 403  # other sessions end
    user.refresh_from_db()
    assert user.check_password("Pirin-Mountain-Lake-77")
    assert events(AuditEventType.PASSWORD_CHANGED).filter(actor=user).count() == 1


def test_change_password_checks_current_and_strength(browser, make_user):
    make_user()
    browser.login_as("ivan@example.com")

    wrong_current = browser.post(
        CHANGE_PASSWORD, {"current_password": "nope", "new_password": "Pirin-Mountain-Lake-77"}, format="json"
    )
    weak = browser.post(
        CHANGE_PASSWORD, {"current_password": STRONG_PASSWORD, "new_password": "12345678"}, format="json"
    )

    assert wrong_current.json()["error"]["code"] == "wrong_current_password"
    assert weak.status_code == 400
    assert weak.json()["error"]["code"] == "validation_error"


def test_must_change_password_blocks_everything_else(browser, make_user):
    make_user(must_change_password=True)
    browser.login_as("ivan@example.com")

    assert browser.get(ME).json()["must_change_password"] is True
    assert browser.get("/api/v1/schema/").status_code == 403

    browser.post(
        CHANGE_PASSWORD,
        {"current_password": STRONG_PASSWORD, "new_password": "Pirin-Mountain-Lake-77"},
        format="json",
    )
    assert browser.get(ME).json()["must_change_password"] is False
    assert browser.get("/api/v1/schema/").status_code == 200


def test_login_is_throttled_per_ip(browser, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"login": "2/min"})

    browser.login_as("a@example.com", "x")
    browser.login_as("b@example.com", "x")
    response = browser.login_as("c@example.com", "x")

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "throttled"
