"""Generic soft delete / restore operations used by every module."""

from collections.abc import Iterator
from contextlib import contextmanager

from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .context import get_current_user
from .exceptions import ConflictError, ProtectedError
from .models import ALIVE, SoftDeleteModel


@contextmanager
def conflict_on_duplicate() -> Iterator[None]:
    """Last line of defence: two people saved the same unique value at the same moment."""
    try:
        with transaction.atomic():
            yield
    except IntegrityError as exc:
        raise ConflictError(_("An active record with the same unique data already exists.")) from exc


def save_record(instance: SoftDeleteModel) -> None:
    with conflict_on_duplicate():
        instance.save()


def ensure_unique(model: type[SoftDeleteModel], field: str, value: str, *, exclude_pk=None, **within) -> None:
    """Friendly field error for a value already used by an alive record.

    ``within`` narrows the check, e.g. ``property=...`` for names unique per hotel.

    Case-insensitive on every database (MySQL compares that way anyway, PostgreSQL does not).
    """
    if model.objects.filter(**{f"{field}__iexact": value}, **within).exclude(pk=exclude_pk).exists():
        raise ValidationError({field: _("This value is already in use.")})


def _active_dependents(instance: SoftDeleteModel) -> list[dict]:
    """Reverse relations that still point at ``instance`` from alive rows.

    Hidden relations (``related_name="+"``, e.g. created_by, history tables)
    are bookkeeping, not business dependencies, and are skipped. So are one-to-one
    extensions without their own soft delete: they are part of the record itself.
    """
    blockers = []
    for rel in instance._meta.related_objects:
        if rel.hidden:
            continue
        if rel.get_accessor_name() in instance.soft_delete_ignored_relations:
            continue
        related_model = rel.related_model
        if rel.one_to_one and not issubclass(related_model, SoftDeleteModel):
            continue
        dependents = related_model._default_manager.filter(**{rel.field.name: instance})
        whole = getattr(related_model, "part_of", None)
        if whole:
            dependents = dependents.filter(**{f"{whole}__deleted_marker": ALIVE})
        count = dependents.count()
        if count:
            blockers.append(
                {
                    "model": related_model._meta.label_lower,
                    "name": str(related_model._meta.verbose_name_plural),
                    "count": count,
                }
            )
    return blockers


def _deleted_parents(instance: SoftDeleteModel) -> list[dict]:
    """Forward relations of ``instance`` pointing at soft-deleted rows."""
    parents = []
    for field in instance._meta.concrete_fields:
        if not isinstance(field, models.ForeignKey) or field.remote_field.hidden:
            continue
        target = field.related_model
        if not issubclass(target, SoftDeleteModel):
            continue
        target_id = getattr(instance, field.attname)
        if target_id is None:
            continue
        if target.all_objects.filter(pk=target_id).deleted().exists():
            parents.append({"field": field.name, "name": str(field.verbose_name)})
    return parents


def check_parents_alive(instance: SoftDeleteModel) -> None:
    parents = _deleted_parents(instance)
    if parents:
        raise ProtectedError(
            _("The record refers to deleted records. Restore them first."),
            details={"deleted_parents": parents},
        )


def _state_fields(instance: SoftDeleteModel) -> list[str]:
    fields = ["deleted_at", "deleted_by", "deleted_marker"]
    if any(f.name == "updated_at" for f in instance._meta.concrete_fields):
        fields.append("updated_at")
    return fields


def _lock(instance: SoftDeleteModel) -> SoftDeleteModel:
    return type(instance).all_objects.select_for_update().get(pk=instance.pk)


@transaction.atomic
def soft_delete(instance: SoftDeleteModel) -> None:
    """Mark ``instance`` as deleted. Refuses while alive records depend on it."""
    locked = _lock(instance)
    if not locked.is_deleted:
        locked.check_can_soft_delete()
        blockers = _active_dependents(locked)
        if blockers:
            raise ProtectedError(
                _("The record is used by other active records and cannot be deleted."),
                details={"dependents": blockers},
            )
        locked.deleted_at = timezone.now()
        locked.deleted_by = get_current_user()
        locked.deleted_marker = locked.pk
        locked.save(update_fields=_state_fields(locked))
    instance.refresh_from_db()


@transaction.atomic
def restore(instance: SoftDeleteModel) -> None:
    """Bring a soft-deleted record back.

    Fails if a record it points to is itself deleted, or if an alive record
    now holds the same unique values (e.g. a new room with the same number).
    """
    locked = _lock(instance)
    if locked.is_deleted:
        check_parents_alive(locked)
        locked.deleted_at = None
        locked.deleted_by = None
        locked.deleted_marker = ALIVE
        with conflict_on_duplicate():
            locked.save(update_fields=_state_fields(locked))
    instance.refresh_from_db()
