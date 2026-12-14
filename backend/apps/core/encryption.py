"""Encrypted columns for data that must not be readable in the database or in its backups.

The keys are in the environment, never in the database. Encrypted values cannot be searched:
for an exact search store ``blind_index(value)`` in a second column.
"""

import hashlib
import hmac

from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings
from django.core.checks import Error
from django.db import models


def _cipher() -> MultiFernet:
    return MultiFernet([Fernet(key) for key in settings.PERSONAL_DATA_KEYS])


def blind_index(value: str) -> str:
    """The same for the same value, but useless without the key. Empty for an empty value."""
    if not value:
        return ""
    return hmac.new(settings.PERSONAL_DATA_INDEX_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def mask(value: str) -> str:
    """Enough to recognise the number, not to use it."""
    return f"••••{value[-2:]}" if len(value) > 4 else "••••" if value else ""


class EncryptedTextField(models.TextField):
    """Plain text in Python, encrypted in the database. Change history shows only that it changed."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return _cipher().encrypt(value.encode()).decode() if value else value

    def from_db_value(self, value, _expression, _connection):
        return _cipher().decrypt(value.encode()).decode() if value else value


def check_keys(app_configs, **kwargs) -> list[Error]:
    try:
        valid = bool(settings.PERSONAL_DATA_INDEX_KEY and settings.PERSONAL_DATA_KEYS and _cipher())
    except ValueError:
        valid = False
    if valid:
        return []
    hint = "Run `python manage.py generate_data_keys` and put the two lines in .env."
    message = "PERSONAL_DATA_KEYS or PERSONAL_DATA_INDEX_KEY is missing or wrong."
    return [Error(message, hint=hint, id="core.E001")]
