import pytest

from apps.core.context import acting_as
from apps.core.services import soft_delete
from tests.testapp.models import Category

pytestmark = pytest.mark.django_db


@pytest.fixture
def alice(django_user_model):
    return django_user_model.objects.create_user("alice@example.com", "x", first_name="Alice", last_name="A")


@pytest.fixture
def bob(django_user_model):
    return django_user_model.objects.create_user("bob@example.com", "x", first_name="Bob", last_name="B")


def test_authorship_is_taken_from_current_user(alice, bob):
    with acting_as(alice):
        category = Category.objects.create(code="A", name="Alpha")
    with acting_as(bob):
        category.name = "Alpha 2"
        category.save()

    category.refresh_from_db()
    assert category.created_by == alice
    assert category.updated_by == bob


def test_update_fields_still_records_editor(alice, bob):
    with acting_as(alice):
        category = Category.objects.create(code="A", name="Alpha")
    with acting_as(bob):
        category.name = "Alpha 2"
        category.save(update_fields=["name"])

    category.refresh_from_db()
    assert category.updated_by == bob


def test_without_user_authorship_stays_empty():
    category = Category.objects.create(code="A", name="Alpha")
    assert category.created_by is None
    assert category.updated_by is None


def test_public_id_is_unique():
    first = Category.objects.create(code="A", name="Alpha")
    second = Category.objects.create(code="B", name="Beta")
    assert first.public_id and second.public_id and first.public_id != second.public_id


def test_history_records_every_change_including_soft_delete(alice):
    with acting_as(alice):
        category = Category.objects.create(code="A", name="Alpha")
        category.name = "Alpha 2"
        category.save()
        soft_delete(category)

    history = list(category.history.order_by("history_date"))
    assert [h.history_type for h in history] == ["+", "~", "~"]
    assert history[0].name == "Alpha"
    assert history[-1].deleted_marker == category.pk
