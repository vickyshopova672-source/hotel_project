"""Adds the category for penalties: compensation, not payment for a supply (VAT Act, art. 26 (2))."""

from datetime import date

from django.db import migrations

NAME, NAME_EN = "Неустойки", "Penalties"
GROUND = "чл. 26, ал. 2 от ЗДДС"


def add(apps, schema_editor):
    category = apps.get_model("nomenclatures", "VatCategory")
    if category.objects.filter(is_penalty=True).exists():
        return
    penalties = category.objects.filter(name=NAME, deleted_marker=0).first()
    if penalties is None:
        penalties = category(
            name=NAME, translations={"en": NAME_EN}, search_text=f"{NAME} {NAME_EN}", legal_ground=GROUND
        )
        penalties.save()
        apps.get_model("nomenclatures", "VatRate").objects.create(
            category=penalties, rate="0.00", valid_from=date(2025, 1, 1)
        )
    category.objects.filter(pk=penalties.pk).update(is_penalty=True)


class Migration(migrations.Migration):
    dependencies = [("nomenclatures", "0005_historicalvatcategory_is_penalty_and_more")]

    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
