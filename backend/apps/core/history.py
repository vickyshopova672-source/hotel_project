"""Readable change history of a record, built from django-simple-history."""

from typing import Any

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
}
MAX_ENTRIES = 200


def _plain(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float | str | list | dict):
        return value
    return str(value)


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
    entries = []
    for index, record in enumerate(records[:MAX_ENTRIES]):
        previous = records[index + 1] if index + 1 < len(records) else None
        changes = []
        if previous is not None:
            delta = record.diff_against(previous, foreign_keys_are_objs=True)
            changes = [
                {"field": c.field, "old": _plain(c.old), "new": _plain(c.new)}
                for c in delta.changes
                if c.field not in _HIDDEN_FIELDS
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
