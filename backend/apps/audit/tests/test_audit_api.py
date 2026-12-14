from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services
from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from conftest import STRONG_PASSWORD

pytestmark = pytest.mark.django_db

URL = "/api/v1/audit-events/"


@pytest.fixture
def boss():
    user = services.create_superadmin(
        email="boss@example.com", first_name="Boss", last_name="Hotel", password=STRONG_PASSWORD
    )
    client = APIClient()
    client.force_login(user)
    return client


def test_filters(boss):
    record_event(AuditEventType.LOGIN_FAILED, actor_email="ghost@example.com", success=False)

    failed = boss.get(URL, {"event_type": "auth.login_failed"}).json()
    assert [e["actor_email"] for e in failed["results"]] == ["ghost@example.com"]
    assert boss.get(URL, {"success": "false"}).json()["count"] == 1
    assert boss.get(URL, {"search": "ghost"}).json()["count"] == 1


def test_date_filter_uses_local_days(boss, monkeypatch):
    # 23:30 UTC on 1 June is already 2 June in Sofia.
    moment = datetime(2026, 6, 1, 23, 30, tzinfo=ZoneInfo("UTC"))
    monkeypatch.setattr(timezone, "now", lambda: moment)
    record_event(AuditEventType.LOGIN_FAILED, actor_email="night@example.com")
    monkeypatch.undo()

    def found(day):
        return boss.get(URL, {"occurred_from": day, "occurred_to": day}).json()["count"]

    assert found("2026-06-02") == 1
    assert found("2026-06-01") == 0
    assert found((timezone.localdate() + timedelta(days=1)).isoformat()) == 0


def test_events_cannot_be_changed_through_the_api(boss):
    event = record_event(AuditEventType.LOGOUT)
    for method in (boss.patch, boss.put, boss.delete):
        assert method(f"{URL}{event.pk}/").status_code in (403, 405)


def test_django_admin_list_opens(boss):
    record_event(AuditEventType.LOGOUT)
    assert boss.get("/admin/audit/auditevent/").status_code == 200
