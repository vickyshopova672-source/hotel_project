from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.catalog.models import HotelService, Service, ServiceCategory, ServicePrice
from apps.conftest import client_for
from apps.nomenclatures.models import AgeGroup, VatCategory
from apps.organizations.models import Outlet

pytestmark = pytest.mark.django_db
API = "/api/v1/"


@pytest.fixture
def massage():
    return Service.objects.create(
        name="Масаж",
        translations={"en": "Massage"},
        category=ServiceCategory.objects.get(name="Спа и уелнес"),
        vat_category=VatCategory.objects.first(),
    )


@pytest.fixture
def spa(hotel, beta):
    return Outlet.objects.create(property=hotel, company=beta, name="Spa", outlet_type="spa")


@pytest.fixture
def offer(massage, spa):
    return HotelService.objects.create(service=massage, outlet=spa)


@pytest.fixture
def child():
    return AgeGroup.objects.get(name="Дете")


def post(client, path, data=None):
    return client.post(f"{API}{path}/", data, format="json")


def errors(response):
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


def add_price(client, offer, price, start, end=None, age_group=None):
    data = {"hotel_service": str(offer.public_id), "price": price, "valid_from": start, "valid_to": end}
    if age_group:
        data["age_group"] = str(age_group.public_id)
    return post(client, "service-prices", data)


# --------------------------------------------------------------------------
# The shared list
# --------------------------------------------------------------------------
def test_create_service_and_find_it_in_every_language(boss):
    data = {
        "name": "Паркомясто",
        "translations": {"en": "Parking space"},
        "category": str(ServiceCategory.objects.get(name="Паркинг").public_id),
        "unit": "day",
        "vat_category": str(VatCategory.objects.first().public_id),
    }
    assert post(boss, "services", data).status_code == 201
    assert boss.get(f"{API}services/", {"search": "space"}).json()["count"] == 1
    assert "name" in errors(post(boss, "services", data))
    assert "unit" in errors(post(boss, "services", {**data, "name": "Друго", "unit": "parsec"}))


def test_records_in_use_cannot_be_deleted(boss, massage, spa, offer):
    for path, record in [
        ("service-categories", massage.category),
        ("vat-categories", massage.vat_category),
        ("services", massage),
        ("outlets", spa),
    ]:
        assert boss.delete(f"{API}{path}/{record.public_id}/").status_code == 409, path


# --------------------------------------------------------------------------
# Services of a hotel
# --------------------------------------------------------------------------
def test_the_seller_is_the_company_of_the_outlet(boss, massage, spa):
    data = {"service": str(massage.public_id), "outlet": str(spa.public_id)}
    response = post(boss, "hotel-services", data)
    assert response.status_code == 201, response.json()
    assert response.json()["company_name"] == "Beta"
    assert response.json()["current_price"] is None
    assert "service" in errors(post(boss, "hotel-services", data))


def test_outlet_must_stay_in_the_same_hotel(boss, hotel, other_hotel, beta, offer):
    url = f"{API}hotel-services/{offer.public_id}/"
    bar = Outlet.objects.create(property=hotel, company=beta, name="Bar", outlet_type="bar")
    foreign = Outlet.objects.create(property=other_hotel, company=beta, name="Spa", outlet_type="spa")
    assert boss.patch(url, {"outlet": str(bar.public_id)}, format="json").status_code == 200
    assert "outlet" in errors(boss.patch(url, {"outlet": str(foreign.public_id)}, format="json"))


def test_inactive_service_is_not_offered_anew(boss, hotel, beta, massage, offer):
    massage.is_active = False
    massage.save()
    bar = Outlet.objects.create(property=hotel, company=beta, name="Bar", outlet_type="bar")
    data = {"service": str(massage.public_id), "outlet": str(bar.public_id)}
    assert "service" in errors(post(boss, "hotel-services", data))
    url = f"{API}hotel-services/{offer.public_id}/"
    assert boss.patch(url, {"is_active": False}, format="json").status_code == 200


# --------------------------------------------------------------------------
# Prices
# --------------------------------------------------------------------------
def test_price_rules(boss, offer, child):
    assert add_price(boss, offer, "50.00", "2027-06-01", "2027-08-31").status_code == 201
    assert "valid_from" in errors(add_price(boss, offer, "60.00", "2027-08-31", "2027-09-30"))
    assert "valid_from" in errors(add_price(boss, offer, "60.00", "2027-01-01"))
    assert "valid_to" in errors(add_price(boss, offer, "60.00", "2027-10-02", "2027-10-01"))
    assert "price" in errors(add_price(boss, offer, "-1", "2027-10-01"))
    # Another age group has its own periods; free is a valid price.
    assert add_price(boss, offer, "0", "2027-06-01", "2027-08-31", child).status_code == 201


def test_new_lasting_price_ends_the_previous_one(boss, offer, child):
    add_price(boss, offer, "50", "2027-01-01")
    add_price(boss, offer, "25", "2027-01-01", age_group=child)
    assert add_price(boss, offer, "55", "2027-04-01").status_code == 201

    assert ServicePrice.objects.get(price=50).valid_to == date(2027, 3, 31)
    assert ServicePrice.objects.get(price=25).valid_to is None
    assert offer.price_on(date(2027, 3, 31)) == Decimal("50")
    assert offer.price_on(date(2027, 4, 1)) == Decimal("55")


def test_refused_price_leaves_the_previous_one_unchanged(boss, offer):
    add_price(boss, offer, "70", "2027-06-01", "2027-06-30")
    ServicePrice.objects.create(hotel_service=offer, price=50, valid_from=date(2027, 1, 1), valid_to=None)
    assert "valid_from" in errors(add_price(boss, offer, "55", "2027-04-01"))
    assert ServicePrice.objects.get(price=50).valid_to is None


def test_age_group_without_own_price_pays_the_general_one(offer, child):
    adult = AgeGroup.objects.get(name="Възрастен")
    day = date(2027, 1, 1)
    ServicePrice.objects.create(hotel_service=offer, price=50, valid_from=day)
    ServicePrice.objects.create(hotel_service=offer, price=25, valid_from=day, age_group=child)
    assert offer.price_on(day) == 50
    assert offer.price_on(day, child) == 25
    assert offer.price_on(day, adult) == 50
    assert offer.price_on(day - timedelta(days=1), child) is None


def test_current_price_and_restore(boss, offer):
    today = str(timezone.localdate())
    created = add_price(boss, offer, "50", today, today)
    url = f"{API}service-prices/{created.json()['id']}/"
    offer_url = f"{API}hotel-services/{offer.public_id}/"
    assert boss.get(offer_url).json()["current_price"] == "50.00"

    assert boss.delete(url).status_code == 204
    assert boss.get(offer_url).json()["current_price"] is None
    add_price(boss, offer, "60", today)
    assert "valid_from" in errors(boss.post(f"{url}restore/"))


def test_prices_do_not_block_deleting_the_hotel_service(boss, offer):
    add_price(boss, offer, "50", "2027-01-01")
    assert boss.delete(f"{API}hotel-services/{offer.public_id}/").status_code == 204


def test_hotel_services_by_the_company_that_sells_them(boss, offer, alpha, beta):
    # The spa belongs to Beta.
    for company, count in ((beta, 1), (alpha, 0)):
        url = f"{API}hotel-services/?company={company.public_id}"
        assert boss.get(url).json()["count"] == count


# --------------------------------------------------------------------------
# Rights
# --------------------------------------------------------------------------
def test_user_works_only_with_services_of_own_hotels(hotel, other_hotel, beta, massage, offer, make_manager):
    outlet = Outlet.objects.create(property=other_hotel, company=beta, name="Spa", outlet_type="spa")
    foreign = HotelService.objects.create(service=massage, outlet=outlet)
    ServicePrice.objects.create(hotel_service=foreign, price=9, valid_from=date(2027, 1, 1))
    client = client_for(make_manager(properties=[hotel], codes=["services.view", "services.manage"]))

    assert client.get(f"{API}hotel-services/").json()["count"] == 1
    assert client.get(f"{API}service-prices/").json()["count"] == 0
    assert "hotel_service" in errors(add_price(client, foreign, "1", "2027-01-01"))
    data = {"service": str(massage.public_id), "outlet": str(outlet.public_id)}
    assert "outlet" in errors(post(client, "hotel-services", data))
    # The shared list is readable, but changed only with the right for nomenclatures.
    assert client.get(f"{API}services/options/").status_code == 200
    assert client.delete(f"{API}services/{massage.public_id}/").status_code == 403


def test_viewer_cannot_change_prices(hotel, offer, make_manager):
    client = client_for(make_manager(properties=[hotel], codes=["services.view"]))
    assert client.get(f"{API}service-prices/").status_code == 200
    assert add_price(client, offer, "1", "2027-01-01").status_code == 403


def test_list_does_not_query_per_service(boss, spa, massage, django_assert_max_num_queries):
    for number in range(15):
        service = Service.objects.create(
            name=f"S{number}", category=massage.category, vat_category=massage.vat_category
        )
        offer = HotelService.objects.create(service=service, outlet=spa)
        ServicePrice.objects.create(hotel_service=offer, price=number, valid_from=date(2026, 1, 1))
    with django_assert_max_num_queries(10):
        assert boss.get(f"{API}hotel-services/").json()["count"] == 15
