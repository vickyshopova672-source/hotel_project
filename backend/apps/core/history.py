"""Readable change history of a record, built from django-simple-history."""

from typing import Any

from .encryption import EncryptedTextField
from .models import ALIVE

# Bookkeeping fields: the entry itself already says who and when.
_HIDDEN_FIELDS = {
    "updated_at",
    "updated_by",
    "deleted_at",
    "deleted_by",
    "deleted_marker",
    "password_changed_at",
    "search_text",
    "number_key",
    "display_name",
    "terms",  # the name of the policy says it
    "personal_number_index",
    "document_number_index",
}
MAX_ENTRIES = 200


def _plain(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float | str | list | dict):
        return value
    return str(value)


def _change(change, many_to_many: dict[str, str], encrypted: set[str]) -> dict[str, Any]:
    """Many-to-many values come as rows of the linking table; show the records they point to."""

    def value(raw):
        if change.field in encrypted:
            return "••••" if raw else ""
        target = many_to_many.get(change.field)
        return sorted(str(row[target]) for row in raw) if target else _plain(raw)

    return {"field": change.field, "old": value(change.old), "new": value(change.new)}


def _entry_type(current, previous) -> str:
    if previous is None:
        return "created" if current.history_type == "+" else "changed"
    was_deleted = previous.deleted_marker != ALIVE
    is_deleted = current.deleted_marker != ALIVE
    if is_deleted and not was_deleted:
        return "deleted"
    if was_deleted and not is_deleted:
        return "restored"
    return "changed"


def record_history(instance) -> list[dict[str, Any]]:
    """Newest first. Saves that changed nothing visible are left out."""
    records = list(
        instance.history.select_related("history_user").order_by("-history_date", "-history_id")[
            : MAX_ENTRIES + 1
        ]
    )
    # Field name -> name of its column in the linking table.
    many_to_many = {field.name: field.m2m_reverse_field_name() for field in instance._meta.many_to_many}
    fields = instance._meta.concrete_fields
    encrypted = {field.name for field in fields if isinstance(field, EncryptedTextField)}
    entries = []
    for index, record in enumerate(records[:MAX_ENTRIES]):
        previous = records[index + 1] if index + 1 < len(records) else None
        changes = []
        if previous is not None:
            delta = record.diff_against(previous, foreign_keys_are_objs=True)
            changes = [
                _change(change, many_to_many, encrypted)
                for change in delta.changes
                if change.field not in _HIDDEN_FIELDS
            ]
        entry_type = _entry_type(record, previous)
        if entry_type == "changed" and not changes and previous is not None:
            continue
        entries.append(
            {
                "id": record.history_id,
                "type": entry_type,
                "at": record.history_date,
                "user": record.history_user.get_full_name() if record.history_user else None,
                "changes": changes,
            }
        )
    return entries
