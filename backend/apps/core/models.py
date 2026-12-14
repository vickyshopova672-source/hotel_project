"""Abstract building blocks for every domain model.

Every business model should inherit from ``BaseModel``, which gives it:

* ``public_id``  – a UUID used in URLs and the API (internal integer ids stay private);
* ``created_at`` / ``updated_at`` and ``created_by`` / ``updated_by``;
* soft delete – records are never physically removed from the UI (see below);
* full change history (django-simple-history).

Soft delete and uniqueness
--------------------------
A soft-deleted row keeps its values, so a plain unique index would block
re-creating e.g. room "101" after the old one was deleted. MySQL does not
support partial (conditional) unique indexes, so instead every soft-deletable
model has ``deleted_marker``: ``0`` while the row is alive and its own primary
key once deleted. Declare uniqueness with ``unique_alive(...)``, which adds
``deleted_marker`` to the index. This works identically on MySQL and PostgreSQL.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

from .context import get_current_user
from .exceptions import HardDeleteForbidden

ALIVE = 0


# --------------------------------------------------------------------------
# Query sets / managers
# --------------------------------------------------------------------------
class SoftDeleteQuerySet(models.QuerySet):
    def alive(self) -> "SoftDeleteQuerySet":
        return self.filter(deleted_marker=ALIVE)

    def deleted(self) -> "SoftDeleteQuerySet":
        return self.exclude(deleted_marker=ALIVE)

    def delete(self):  # noqa: D401 - Django API
        raise HardDeleteForbidden(
            "Bulk physical deletion is disabled. Use apps.core.services.soft_delete() per record."
        )


class AliveManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Default manager: hides soft-deleted rows."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        return super().get_queryset().alive()


class AllObjectsManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Includes soft-deleted rows. Use for restore screens and reports."""


def unique_alive(*fields: str, name: str) -> models.UniqueConstraint:
    """Unique constraint that ignores soft-deleted rows (portable across databases)."""
    return models.UniqueConstraint(fields=[*fields, "deleted_marker"], name=name)


# --------------------------------------------------------------------------
# Mixins
# --------------------------------------------------------------------------
class PublicIdModel(models.Model):
    public_id = models.UUIDField(_("public id"), default=uuid.uuid4, unique=True, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(_("created at"), auto_now_add=True, editable=False)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True, editable=False)

    class Meta:
        abstract = True


class AuthoredModel(models.Model):
    """Stores who created and who last changed the record (taken from the current user)."""

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("created by"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("updated by"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
    )

    class Meta:
        abstract = True

    def save(self, *args, **kwargs) -> None:
        user = get_current_user()
        if user is not None:
            if self._state.adding and self.created_by_id is None:
                self.created_by = user
            self.updated_by = user
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "updated_by"}
        super().save(*args, **kwargs)


class SoftDeleteModel(models.Model):
    """Never deleted physically from the application; see module docstring.

    Use ``apps.core.services.soft_delete`` / ``restore`` - they check
    dependencies and keep the history consistent.
    """

    deleted_at = models.DateTimeField(_("deleted at"), null=True, blank=True, editable=False)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("deleted by"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
    )
    deleted_marker = models.BigIntegerField(default=ALIVE, editable=False, db_index=True)

    objects = AliveManager()
    all_objects = AllObjectsManager()

    # Reverse relations (accessor names) that must NOT block soft deletion.
    soft_delete_ignored_relations: tuple[str, ...] = ()
    # Name of the foreign key to the record this one is a part of. When that record is deleted,
    # its parts do not keep other records in use, although they are not marked as deleted.
    part_of: str | None = None

    class Meta:
        abstract = True

    @property
    def is_deleted(self) -> bool:
        return self.deleted_marker != ALIVE

    def check_can_soft_delete(self) -> None:
        """Hook for model-specific rules; raise a DomainError to refuse deletion."""

    def delete(self, *args, **kwargs):
        raise HardDeleteForbidden(
            f"{type(self).__name__} cannot be deleted physically. Use apps.core.services.soft_delete()."
        )

    def hard_delete(self, *args, **kwargs):
        """Physical delete. Only for maintenance code (e.g. GDPR tooling, data fixes), never from the UI."""
        return super().delete(*args, **kwargs)


class BaseModel(PublicIdModel, TimeStampedModel, AuthoredModel, SoftDeleteModel):
    """Base class for all business models."""

    history = HistoricalRecords(inherit=True)

    class Meta:
        abstract = True
