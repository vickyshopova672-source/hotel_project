import pytest
from django.test import RequestFactory, override_settings

from apps.audit.models import AuditEvent, AuditEventType
from apps.audit.services import record_event
from apps.core.context import acting_as
from apps.core.exceptions import HardDeleteForbidden

pytestmark = pytest.mark.django_db


def test_event_captures_actor_target_and_request(make_user):
    user = make_user()
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.5", HTTP_USER_AGENT="pytest")

    with acting_as(user):
        event = record_event(AuditEventType.PASSWORD_CHANGED, request=request, target=user, data={"x": 1})

    assert event.actor == user
    assert event.actor_email == user.email
    assert event.target_type == "accounts.user"
    assert event.target_id == str(user.public_id)
    assert event.ip_address == "10.0.0.5"
    assert event.user_agent == "pytest"
    assert event.data == {"x": 1}


def test_events_are_append_only():
    event = record_event(AuditEventType.LOGOUT)

    with pytest.raises(HardDeleteForbidden):
        event.save()
    with pytest.raises(HardDeleteForbidden):
        event.delete()
    with pytest.raises(HardDeleteForbidden):
        AuditEvent.objects.all().delete()
    with pytest.raises(HardDeleteForbidden):
        AuditEvent.objects.update(success=False)


def test_forwarded_ip_is_ignored_without_trusted_proxy():
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.5", HTTP_X_FORWARDED_FOR="6.6.6.6")
    assert record_event(AuditEventType.LOGOUT, request=request).ip_address == "10.0.0.5"


@override_settings(NUM_PROXIES=1)
def test_forwarded_ip_is_used_behind_one_proxy():
    request = RequestFactory().get("/", REMOTE_ADDR="172.17.0.1", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.7")
    # The client could forge the first entry; nginx appends the real address last.
    assert record_event(AuditEventType.LOGOUT, request=request).ip_address == "203.0.113.7"
