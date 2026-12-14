"""First categories of services. They can be renamed, deactivated or deleted."""

from django.db import migrations

CATEGORIES = [
    ("Към настаняването", "Accommodation extras"),
    ("Паркинг", "Parking"),
    ("Спа и уелнес", "Spa and wellness"),
    ("Трансфер", "Transfer"),
    ("Други", "Other"),
]


def load(apps, schema_editor):
    category = apps.get_model("catalog", "ServiceCategory")
    if not category.objects.exists():
        category.objects.bulk_create(
            [
                category(name=name, translations={"en": name_en}, search_text=f"{name} {name_en}")
                for name, name_en in CATEGORIES
            ]
        )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
