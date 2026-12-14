"""The compiled translations are committed (servers have no build step for them)."""

from io import BytesIO
from pathlib import Path

from babel.messages.mofile import read_mo
from babel.messages.pofile import read_po
from django.conf import settings


def test_compiled_translations_are_up_to_date():
    folder = Path(settings.BASE_DIR) / "locale" / "bg" / "LC_MESSAGES"
    source = read_po(BytesIO((folder / "django.po").read_bytes()))
    compiled = read_mo(BytesIO((folder / "django.mo").read_bytes()))

    expected = {m.id: m.string for m in source if m.id}
    assert all(expected.values()), "untranslated message in django.po"
    assert {m.id: m.string for m in compiled if m.id} == expected, "run pybabel compile (see django.po)"
