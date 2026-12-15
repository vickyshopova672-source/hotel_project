"""Texts stored in every language, for documents that are printed later in any of them."""

from collections.abc import Callable

from django.conf import settings
from django.utils.translation import override


def in_every_language(describe: Callable[[], str]) -> dict:
    """``{"description": <main language>, "translations": {<other language>: ...}}``."""
    texts = {}
    for language, _name in settings.LANGUAGES:
        with override(language):
            texts[language] = describe()
    return {"description": texts.pop(settings.LANGUAGE_CODE), "translations": texts}
