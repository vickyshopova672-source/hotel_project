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

    def texts(catalog):
        # A message with a plural has lists of texts.
        pairs = ((m.id, m.string) if m.pluralizable else ([m.id], [m.string]) for m in catalog if m.id)
        return {tuple(ids): tuple(strings) for ids, strings in pairs}

    expected = texts(source)
    assert all(all(strings) for strings in expected.values()), "untranslated message in django.po"
    assert texts(compiled) == expected, "run pybabel compile (see django.po)"
