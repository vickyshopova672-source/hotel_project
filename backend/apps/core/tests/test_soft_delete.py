import pytest

from apps.core.context import acting_as
from apps.core.exceptions import ConflictError, HardDeleteForbidden, ProtectedError
from apps.core.services import restore, soft_delete
from tests.testapp.models import Category, Item

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user("operator@example.com", "x", first_name="Op", last_name="Er")


def test_soft_delete_hides_record_but_keeps_it(user):
    category = Category.objects.create(code="A", name="Alpha")

    with acting_as(user):
        soft_delete(category)

    assert category.is_deleted
    assert category.deleted_by == user
    assert category.deleted_at is not None
    assert category.deleted_marker == category.pk
    assert not Category.objects.filter(pk=category.pk).exists()
    assert Category.all_objects.filter(pk=category.pk).exists()


def test_physical_delete_is_forbidden():
    category = Category.objects.create(code="A", name="Alpha")

    with pytest.raises(HardDeleteForbidden):
        category.delete()
    with pytest.raises(HardDeleteForbidden):
        Category.objects.all().delete()


def test_unique_value_can_be_reused_after_deletion():
    old = Category.objects.create(code="A", name="Old")
    soft_delete(old)

    Category.objects.create(code="A", name="New")

    assert Category.all_objects.filter(code="A").count() == 2


def test_restore_conflicts_with_alive_duplicate():
    old = Category.objects.create(code="A", name="Old")
    soft_delete(old)
    Category.objects.create(code="A", name="New")

    with pytest.raises(ConflictError):
        restore(old)

    old.refresh_from_db()
    assert old.is_deleted


def test_restore_brings_record_back():
    category = Category.objects.create(code="A", name="Alpha")
    soft_delete(category)

    restore(category)

    assert not category.is_deleted
    assert category.deleted_by is None
    assert Category.objects.filter(pk=category.pk).exists()


def test_cannot_delete_record_with_active_dependents():
    category = Category.objects.create(code="A", name="Alpha")
    item = Item.objects.create(category=category, name="Thing")

    with pytest.raises(ProtectedError) as exc_info:
        soft_delete(category)
    assert exc_info.value.details["dependents"][0]["count"] == 1

    soft_delete(item)
    soft_delete(category)
    assert category.is_deleted


def test_cannot_restore_record_whose_parent_is_deleted():
    category = Category.objects.create(code="A", name="Alpha")
    item = Item.objects.create(category=category, name="Thing")
    soft_delete(item)
    soft_delete(category)

    with pytest.raises(ProtectedError):
        restore(item)

    restore(category)
    restore(item)
    assert not item.is_deleted


def test_soft_delete_twice_is_noop():
    category = Category.objects.create(code="A", name="Alpha")
    soft_delete(category)
    first_deleted_at = category.deleted_at

    soft_delete(category)

    assert category.deleted_at == first_deleted_at
