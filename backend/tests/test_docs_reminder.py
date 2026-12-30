"""The reminder before a commit, and that every module has a description."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("docs_reminder", ROOT / "scripts" / "docs_reminder.py")
docs_reminder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs_reminder)

KNOWN = {"pricing": "pricing", "catalog": "catalog", "services": "catalog"}


def remind(*changed):
    return docs_reminder.reminders(list(changed), KNOWN)


def test_code_without_its_description():
    assert remind("backend/apps/pricing/services.py", "frontend/src/modules/pricing/api.ts") == (
        ["pricing"],
        [],
    )
    assert remind("backend/apps/pricing/services.py", "docs/dev/modules/pricing.md") == ([], [])
    assert remind("backend/apps/pricing/services.py", "docs/dev/modules/catalog.md") == (["pricing"], [])


def test_screens_with_another_name_belong_to_the_description_that_names_them():
    assert remind("frontend/src/modules/services/ServicesPage.tsx") == (["catalog"], [])


def test_tests_and_migrations_need_no_description():
    assert remind(
        "backend/apps/pricing/tests/test_calculator.py",
        "backend/apps/pricing/migrations/0001_initial.py",
        "frontend/src/modules/pricing/pricing.test.tsx",
        "frontend/src/modules/modules.test.tsx",
        "backend/apps/conftest.py",
        "backend/locale/bg/LC_MESSAGES/django.po",
        "README.md",
    ) == ([], [])


def test_new_module_without_a_description():
    assert remind("backend/apps/spa/models.py") == ([], ["spa"])


def test_every_module_is_described():
    folders = [*(ROOT / "backend/apps").glob("*/apps.py"), *(ROOT / "frontend/src/modules").glob("*/api.ts")]
    modules = {path.parent.name for path in folders}
    assert len(modules) > 15
    assert modules <= set(docs_reminder.descriptions())
