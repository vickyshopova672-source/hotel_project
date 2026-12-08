import pytest
from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.core.services import restore, soft_delete

pytestmark = pytest.mark.django_db

PASSWORD = "correct horse battery staple"


def make_user(email="ivan@example.com", **extra) -> User:
    return User.objects.create_user(email, PASSWORD, first_name="Ivan", last_name="Petrov", **extra)


def test_email_is_normalized():
    user = make_user("  Ivan@Example.COM ")
    assert user.email == "ivan@example.com"


def test_login_is_case_insensitive():
    make_user()
    assert authenticate(username="IVAN@example.com", password=PASSWORD) is not None
    assert authenticate(username="ivan@example.com", password="wrong") is None
    assert authenticate(username="nobody@example.com", password=PASSWORD) is None


def test_inactive_and_deleted_users_cannot_log_in():
    inactive = make_user("inactive@example.com", is_active=False)
    deleted = make_user("deleted@example.com")
    soft_delete(deleted)

    assert authenticate(username=inactive.email, password=PASSWORD) is None
    assert authenticate(username=deleted.email, password=PASSWORD) is None


def test_email_can_be_reused_after_user_is_deleted_but_not_while_alive():
    old = make_user()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_user()

    soft_delete(old)
    make_user()


def test_password_is_not_stored_in_history():
    user = make_user()
    assert not hasattr(user.history.first(), "password")


def test_password_change_is_timestamped():
    user = make_user()
    assert user.password_changed_at is not None


def test_only_one_superadmin_can_exist():
    admin = User.objects.create_superuser("root@example.com", PASSWORD, first_name="Root", last_name="Admin")
    assert admin.is_superadmin and admin.is_superuser and admin.is_staff
    assert User.objects.get_superadmin() == admin

    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_superuser("second@example.com", PASSWORD, first_name="Second", last_name="Admin")


def test_superadmin_flag_cannot_be_false():
    user = make_user()
    with pytest.raises(IntegrityError), transaction.atomic():
        User.all_objects.filter(pk=user.pk).update(superadmin_flag=False)


def test_regular_users_do_not_occupy_superadmin_slot():
    make_user("a@example.com")
    make_user("b@example.com")
    assert User.objects.get_superadmin() is None


def test_user_restore():
    user = make_user()
    soft_delete(user)
    restore(user)
    assert authenticate(username=user.email, password=PASSWORD) is not None
