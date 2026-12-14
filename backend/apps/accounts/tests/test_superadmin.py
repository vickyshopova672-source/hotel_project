import os
from datetime import timedelta
from pathlib import Path

import pytest
from django.core import mail
from django.core.management import CommandError, call_command
from django.db import connection
from django.utils import timezone

from apps.accounts import services
from apps.accounts.models import SuperadminRecoveryCode, User
from apps.audit.models import AuditEvent, AuditEventType
from apps.core.exceptions import ProtectedError
from apps.core.services import soft_delete
from conftest import STRONG_PASSWORD, BrowserClient

pytestmark = pytest.mark.django_db

RECOVERY = "/api/v1/auth/superadmin-recovery/"
NEW_PASSWORD = "Rila-Seven-Lakes-2027!"
DOCS = Path(__file__).resolve().parents[4] / "docs" / "recovery"


@pytest.fixture
def superadmin():
    return services.create_superadmin(
        email="boss@example.com", first_name="Boss", last_name="Hotel", password=STRONG_PASSWORD
    )


def add_code(code="a" * 40, *, created_ago=0, valid_for=30, used=False) -> str:
    created = timezone.now() - timedelta(minutes=created_ago)
    SuperadminRecoveryCode.objects.create(
        code_hash=services.hash_recovery_code(code),
        created_at=created,
        expires_at=created + timedelta(minutes=valid_for),
        used_at=timezone.now() if used else None,
    )
    return code


def recover(client, code, password=NEW_PASSWORD):
    client.fetch_csrf()
    return client.post(RECOVERY, {"code": code, "new_password": password}, format="json")


# --------------------------------------------------------------------------
# Bootstrap
# --------------------------------------------------------------------------
def test_bootstrap_command_non_interactive(monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERADMIN_PASSWORD", STRONG_PASSWORD)

    call_command(
        "bootstrap_superadmin",
        "--email",
        "Boss@Example.com",
        "--first-name",
        "B",
        "--last-name",
        "H",
        "--no-input",
    )

    boss = User.objects.get_superadmin()
    assert boss.email == "boss@example.com"
    assert boss.must_change_password is True
    assert AuditEvent.objects.filter(event_type=AuditEventType.SUPERADMIN_CREATED).count() == 1


def test_bootstrap_if_missing_skips_when_superadmin_exists(superadmin, capsys):
    call_command(
        "bootstrap_superadmin", "--email", "x@example.com", "--first-name", "X", "--last-name", "Y",
        "--no-input", "--if-missing",
    )  # fmt: skip

    assert "already exists" in capsys.readouterr().out
    assert User.objects.get_superadmin() == superadmin


def test_bootstrap_refuses_second_superadmin(superadmin, monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERADMIN_PASSWORD", STRONG_PASSWORD)
    with pytest.raises(CommandError, match="Вече има суперадмин"):
        call_command(
            "bootstrap_superadmin",
            "--email",
            "x@example.com",
            "--first-name",
            "X",
            "--last-name",
            "Y",
            "--no-input",
        )


def test_bootstrap_rejects_weak_password(monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERADMIN_PASSWORD", "123456")
    with pytest.raises(CommandError, match="Password rejected"):
        call_command(
            "bootstrap_superadmin",
            "--email",
            "x@example.com",
            "--first-name",
            "X",
            "--last-name",
            "Y",
            "--no-input",
        )
    assert User.objects.get_superadmin() is None


def test_superadmin_cannot_be_soft_deleted(superadmin):
    with pytest.raises(ProtectedError):
        soft_delete(superadmin)


# --------------------------------------------------------------------------
# Recovery
# --------------------------------------------------------------------------
def test_recovery_resets_password_and_ends_sessions(superadmin, browser):
    old_session = BrowserClient()
    old_session.login_as(superadmin.email)
    User.objects.filter(pk=superadmin.pk).update(
        is_active=False, locked_until=timezone.now() + timedelta(hours=1)
    )
    code = add_code()
    spare = add_code("b" * 40)

    response = recover(browser, code.upper())  # input is case-insensitive

    assert response.status_code == 204, response.json()
    superadmin.refresh_from_db()
    assert superadmin.check_password(NEW_PASSWORD)
    assert superadmin.is_active and not superadmin.is_locked
    assert old_session.get("/api/v1/auth/me/").status_code == 403
    assert not SuperadminRecoveryCode.objects.filter(used_at__isnull=True).exists()
    assert spare  # the spare code was burned as well
    assert AuditEvent.objects.filter(event_type=AuditEventType.SUPERADMIN_RECOVERED).count() == 1
    assert mail.outbox and mail.outbox[0].to == [superadmin.email]
    assert BrowserClient().login_as(superadmin.email, NEW_PASSWORD).status_code == 200


def test_code_is_single_use(superadmin, browser):
    code = add_code()
    assert recover(browser, code).status_code == 204
    assert recover(browser, code, "Another-Strong-Pass-99").json()["error"]["code"] == "invalid_recovery_code"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"created_ago": 31, "valid_for": 30},  # expired
        {"created_ago": 0, "valid_for": 24 * 60},  # lifetime longer than allowed
        {"used": True},  # already used
    ],
)
def test_invalid_codes_are_rejected_and_audited(superadmin, browser, kwargs):
    code = add_code(**kwargs)

    response = recover(browser, code)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_recovery_code"
    assert AuditEvent.objects.filter(event_type=AuditEventType.SUPERADMIN_RECOVERY_FAILED).count() == 1
    superadmin.refresh_from_db()
    assert superadmin.check_password(STRONG_PASSWORD)


def test_unknown_code_is_rejected(superadmin, browser):
    assert recover(browser, "f" * 40).json()["error"]["code"] == "invalid_recovery_code"


def test_weak_password_does_not_burn_the_code(superadmin, browser):
    code = add_code()

    assert recover(browser, code, "123").json()["error"]["code"] == "validation_error"
    assert recover(browser, code).status_code == 204


def test_recovery_requires_csrf(superadmin):
    code = add_code()
    response = BrowserClient().post(RECOVERY, {"code": code, "new_password": NEW_PASSWORD}, format="json")
    assert response.status_code == 403


def test_issue_recovery_code_command(superadmin, browser, capsys):
    call_command("issue_recovery_code", "--minutes", "10")
    code = capsys.readouterr().out.strip().rsplit(" ", 1)[-1]

    assert recover(browser, code).status_code == 204


def _run_dba_script(path: Path) -> str:
    sql = "\n".join(line for line in path.read_text().splitlines() if not line.strip().startswith("--"))
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    with connection.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)
        return cursor.fetchone()[0]


@pytest.mark.skipif(
    connection.vendor not in ("mysql", "postgresql"), reason="DBA scripts are engine-specific"
)
def test_dba_script_produces_a_working_code(superadmin, browser):
    script = DOCS / ("mysql.sql" if connection.vendor == "mysql" else "postgresql.sql")

    code = _run_dba_script(script)

    assert recover(browser, code).status_code == 204


def test_environment_is_not_polluted():
    assert "DJANGO_SUPERADMIN_PASSWORD" not in os.environ
