"""First categories of suppliers. They can be renamed, deactivated or deleted."""

from django.db import migrations

CATEGORIES = [
    ("Храни и напитки", "Food and drinks"),
    ("Пране и текстил", "Laundry and linen"),
    ("Хигиенни материали", "Cleaning supplies"),
    ("Поддръжка и ремонт", "Maintenance and repair"),
    ("Комунални услуги", "Utilities"),
    ("Други", "Other"),
]


def load(apps, schema_editor):
    category = apps.get_model("parties", "SupplierCategory")
    if not category.objects.exists():
        category.objects.bulk_create(
            [
                category(name=name, translations={"en": name_en}, search_text=f"{name} {name_en}")
                for name, name_en in CATEGORIES
            ]
        )


class Migration(migrations.Migration):
    dependencies = [("parties", "0001_initial")]

    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
