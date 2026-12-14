"""Starting data, so that a new installation is usable at once. Everything can be changed in the UI.

Lists that the users already filled in are left alone.
"""

import csv
from datetime import date
from pathlib import Path

from django.db import migrations

COUNTRIES = Path(__file__).resolve().parent.parent / "data" / "countries.csv"

# Not the day the rates became law, only the first day for which this system needs them.
RATES_FROM = date(2025, 1, 1)


def record(model, name, name_en, **fields):
    return model(
        name=name, translations={"en": name_en}, search_text=f"{name} {name_en}", **fields
    )


def countries(model):
    with COUNTRIES.open(encoding="utf-8", newline="") as file:
        return [
            record(model, row["bg"], row["en"], code=row["code"], alpha3=row["alpha3"])
            for row in csv.DictReader(file, delimiter=";")
        ]


def simple(*rows):
    return lambda model: [record(model, name, name_en, **fields) for name, name_en, fields in rows]


LISTS = {
    "Country": countries,
    "Currency": simple(
        ("Евро", "Euro", {"code": "EUR", "symbol": "€"}),
        # Replaced by the euro on 1 January 2026; kept for old documents.
        ("Български лев", "Bulgarian lev", {"code": "BGN", "symbol": "лв.", "is_active": False}),
        ("Щатски долар", "US dollar", {"code": "USD", "symbol": "$"}),
        ("Британска лира", "British pound", {"code": "GBP", "symbol": "£"}),
        ("Швейцарски франк", "Swiss franc", {"code": "CHF", "symbol": "CHF"}),
        ("Румънска лея", "Romanian leu", {"code": "RON", "symbol": "lei"}),
    ),
    "PaymentMethod": simple(
        ("В брой", "Cash", {"kind": "cash"}),
        ("С карта", "Card", {"kind": "card"}),
        ("По банков път", "Bank transfer", {"kind": "bank_transfer"}),
        ("Онлайн плащане", "Online payment", {"kind": "online"}),
        ("Ваучер", "Voucher", {"kind": "voucher"}),
    ),
    "IdentityDocumentType": simple(
        ("Лична карта", "Identity card", {}),
        ("Паспорт", "Passport", {}),
        ("Разрешение за пребиваване", "Residence permit", {}),
        ("Акт за раждане", "Birth certificate", {}),
    ),
    "MealPlan": simple(
        ("Само нощувка", "Room only", {"code": "RO"}),
        ("Нощувка със закуска", "Bed and breakfast", {"code": "BB", "breakfast": True}),
        ("Полупансион", "Half board", {"code": "HB", "breakfast": True, "dinner": True}),
        ("Пълен пансион", "Full board", {"code": "FB", "breakfast": True, "lunch": True, "dinner": True}),
        ("All inclusive", "All inclusive", {"code": "AI", "breakfast": True, "lunch": True, "dinner": True}),
    ),
    "AgeGroup": simple(
        ("Бебе", "Infant", {"from_age": 0, "to_age": 1}),
        ("Дете", "Child", {"from_age": 2, "to_age": 11}),
        ("Възрастен", "Adult", {"from_age": 12}),
    ),
}

VAT = [
    ("Стандартна ставка", "Standard rate", "20.00"),
    ("Нощувки", "Accommodation", "9.00"),
    ("Ресторантьорство", "Restaurant services", "20.00"),
    ("Освободени доставки", "Exempt supplies", "0.00"),
]

AMENITIES = {
    ("Баня", "Bathroom"): [
        ("Душ", "Shower"),
        ("Вана", "Bathtub"),
        ("Сешоар", "Hair dryer"),
        ("Тоалетни принадлежности", "Toiletries"),
        ("Халати и чехли", "Bathrobes and slippers"),
    ],
    ("Стая", "Room"): [
        ("Климатик", "Air conditioning"),
        ("Сейф", "Safe"),
        ("Гардероб", "Wardrobe"),
        ("Бюро", "Desk"),
        ("Балкон", "Balcony"),
    ],
    ("Техника", "Electronics"): [
        ("Wi-Fi", "Wi-Fi"),
        ("Телевизор", "TV"),
        ("Телефон", "Telephone"),
    ],
    ("Храна и напитки", "Food and drink"): [
        ("Минибар", "Minibar"),
        ("Електрическа кана", "Kettle"),
        ("Кафемашина", "Coffee machine"),
        ("Хладилник", "Refrigerator"),
    ],
    ("Достъпност", "Accessibility"): [
        ("Достъпна за инвалидна количка", "Wheelchair accessible"),
    ],
}


def load(apps, schema_editor):
    def model(name):
        return apps.get_model("nomenclatures", name)

    for name, rows in LISTS.items():
        if not model(name).objects.exists():
            model(name).objects.bulk_create(rows(model(name)))

    if not model("VatCategory").objects.exists():
        for name, name_en, rate in VAT:
            category = record(model("VatCategory"), name, name_en)
            category.save()
            model("VatRate").objects.create(category=category, rate=rate, valid_from=RATES_FROM)

    if not model("AmenityCategory").objects.exists():
        for (name, name_en), amenities in AMENITIES.items():
            category = record(model("AmenityCategory"), name, name_en)
            category.save()
            model("Amenity").objects.bulk_create(
                [record(model("Amenity"), *names, category=category) for names in amenities]
            )


class Migration(migrations.Migration):
    dependencies = [("nomenclatures", "0001_initial")]

    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
