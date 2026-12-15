"""Marks the standard category "Нощувки" as the one for the nights in invoices."""

from django.db import migrations


def mark(apps, schema_editor):
    category = apps.get_model("nomenclatures", "VatCategory")
    standard = category.objects.filter(name="Нощувки", deleted_marker=0).first()
    if standard and not category.objects.filter(is_accommodation=True).exists():
        category.objects.filter(pk=standard.pk).update(is_accommodation=True)


class Migration(migrations.Migration):
    dependencies = [("nomenclatures", "0003_historicalvatcategory_is_accommodation_and_more")]

    operations = [migrations.RunPython(mark, migrations.RunPython.noop)]
