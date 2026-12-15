from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.nomenclatures.models import (
    AgeGroup,
    Amenity,
    AmenityCategory,
    Country,
    Currency,
    MealPlan,
    PaymentMethod,
    VatCategory,
)

pytestmark = pytest.mark.django_db
API = "/api/v1/"


def client_with(make_user, *codes, email="ana@example.com"):
    user = make_user(email)
    user.roles.add(Role.objects.create(name=f"Role {email}", permissions=list(codes)))
    client = APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def manager(make_user):
    return client_with(make_user, "nomenclatures.view", "nomenclatures.manage")


def post(client, path, **data):
    return client.post(f"{API}{path}/", data, format="json")


def patch(client, path, record_id, **data):
    return client.patch(f"{API}{path}/{record_id}/", data, format="json")


def errors(response):
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


def test_standard_data_is_loaded():
    assert Country.objects.count() == 250
    assert Country.objects.get(code="BG").alpha3 == "BGR"
    assert Country.objects.get(code="DE").name_in("en") == "Germany"
    assert not Currency.objects.get(code="BGN").is_active
    assert MealPlan.objects.get(code="HB").dinner
    assert Amenity.objects.filter(category__name="Баня").exists()


def test_rights(make_user):
    viewer = client_with(make_user, "nomenclatures.view")
    other = client_with(make_user, email="none@example.com")

    assert viewer.get(f"{API}meal-plans/").status_code == 200
    assert post(viewer, "meal-plans", name="X", code="X").status_code == 403
    assert other.get(f"{API}meal-plans/").status_code == 403
    # Drop-down lists in other forms need no right for the nomenclatures themselves.
    assert len(other.get(f"{API}meal-plans/options/").json()) == 5
    assert len(other.get(f"{API}countries/options/").json()) == 250
    assert APIClient().get(f"{API}meal-plans/options/").status_code == 403


def test_translations(manager):
    response = post(manager, "meal-plans", name="Ултра", code="UAI", translations={"en": "Ultra"})
    assert response.status_code == 201
    assert response.json()["translations"] == {"en": "Ultra"}

    cleared = patch(manager, "meal-plans", response.json()["id"], translations={"en": " "})
    assert cleared.json()["translations"] == {}
    assert "translations" in errors(post(manager, "meal-plans", name="Y", code="Y", translations={"xx": "Y"}))


@pytest.mark.parametrize("term", ["Германия", "германия", "germany", "DEU"])
def test_search_in_every_language(manager, term):
    found = manager.get(f"{API}countries/", {"search": term}).json()["results"]
    assert [country["code"] for country in found] == ["DE"]


def test_names_and_codes_are_unique(manager):
    assert "name" in errors(post(manager, "payment-methods", name="в брой", kind="cash"))
    assert "code" in errors(post(manager, "meal-plans", name="Друго", code="bb"))


def test_standard_codes_are_permanent(manager):
    bulgaria = Country.objects.get(code="BG")
    url = f"{API}countries/{bulgaria.public_id}/"

    refused = manager.delete(url)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "deactivate_instead"
    assert patch(manager, "countries", bulgaria.public_id, code="XX").json()["code"] == "BG"


def test_country_code_format(manager):
    assert "code" in errors(post(manager, "countries", name="Нова", code="b1", alpha3="NEW"))


# --------------------------------------------------------------------------
# VAT
# --------------------------------------------------------------------------
def test_vat_rate_depends_on_the_date(manager):
    category = VatCategory.objects.get(name="Нощувки")
    response = post(
        manager, "vat-rates", category=str(category.public_id), rate="20", valid_from="2030-01-01"
    )
    assert response.status_code == 201

    assert category.rate_on(date(2029, 12, 31)) == Decimal("9")
    assert category.rate_on(date(2030, 1, 1)) == Decimal("20")
    assert category.rate_on(date(2000, 1, 1)) is None


def test_current_rate_ignores_future_and_deleted_rates(manager):
    category = VatCategory.objects.get(name="Нощувки")
    url = f"{API}vat-categories/{category.public_id}/"
    today = timezone.localdate()

    def add(day, rate):
        response = post(manager, "vat-rates", category=str(category.public_id), rate=rate, valid_from=day)
        return response.json()["id"]

    add(today + timedelta(days=1), "20")
    assert manager.get(url).json()["current_rate"] == "9.00"
    newest = add(today, "15")
    assert manager.get(url).json()["current_rate"] == "15.00"
    manager.delete(f"{API}vat-rates/{newest}/")
    assert manager.get(url).json()["current_rate"] == "9.00"


def test_vat_rate_validation(manager):
    category = str(VatCategory.objects.get(name="Нощувки").public_id)
    same_day = post(manager, "vat-rates", category=category, rate="5", valid_from="2025-01-01")
    assert "valid_from" in errors(same_day)
    assert "rate" in errors(
        post(manager, "vat-rates", category=category, rate="101", valid_from="2031-01-01")
    )


def test_vat_category_list_does_not_query_per_row(manager, django_assert_max_num_queries):
    with django_assert_max_num_queries(9):
        assert manager.get(f"{API}vat-categories/").json()["count"] == 5


# --------------------------------------------------------------------------
# Age groups
# --------------------------------------------------------------------------
def test_age_groups_do_not_overlap(manager):
    assert "from_age" in errors(post(manager, "age-groups", name="Тийн", from_age=11, to_age=17))
    assert "from_age" in errors(post(manager, "age-groups", name="Пенсионер", from_age=65))
    assert "to_age" in errors(post(manager, "age-groups", name="Грешна", from_age=10, to_age=5))

    adult = AgeGroup.objects.get(name="Възрастен")
    assert patch(manager, "age-groups", adult.public_id, from_age=18).status_code == 200
    assert post(manager, "age-groups", name="Тийн", from_age=12, to_age=17).status_code == 201


def test_inactive_or_deleted_age_groups_do_not_count(manager):
    child = AgeGroup.objects.get(name="Дете")
    url = f"{API}age-groups/{child.public_id}/"
    assert manager.delete(url).status_code == 204
    assert post(manager, "age-groups", name="Малко дете", from_age=2, to_age=6).status_code == 201
    assert "from_age" in errors(manager.post(f"{url}restore/"))

    inactive = post(manager, "age-groups", name="Стара", from_age=0, to_age=99, is_active=False)
    assert inactive.status_code == 201
    assert "from_age" in errors(patch(manager, "age-groups", inactive.json()["id"], is_active=True))


# --------------------------------------------------------------------------
# Amenities
# --------------------------------------------------------------------------
def test_amenity_category_in_use_cannot_be_deleted(manager):
    category = AmenityCategory.objects.get(name="Достъпност")
    url = f"{API}amenity-categories/{category.public_id}/"
    refused = manager.delete(url)
    assert refused.status_code == 409
    assert refused.json()["error"]["details"]["dependents"][0]["model"] == "nomenclatures.amenity"

    for amenity in category.amenities.all():
        assert manager.delete(f"{API}amenities/{amenity.public_id}/").status_code == 204
    assert manager.delete(url).status_code == 204


def test_history_hides_technical_fields(manager):
    method = PaymentMethod.objects.get(kind="cash")
    patch(manager, "payment-methods", method.public_id, name="Кеш")
    patch(manager, "payment-methods", method.public_id, name="В брой")
    history = manager.get(f"{API}payment-methods/{method.public_id}/history/").json()
    assert history[0]["changes"] == [{"field": "name", "old": "Кеш", "new": "В брой"}]
