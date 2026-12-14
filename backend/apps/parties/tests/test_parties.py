from datetime import timedelta

import pytest
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.conftest import client_for
from apps.parties.models import Client, Supplier, SupplierBankAccount, SupplierCategory

pytestmark = pytest.mark.django_db
API = "/api/v1/"
PERSON = {
    "kind": "person",
    "first_name": "Мария",
    "last_name": "Иванова",
    "email": "maria@example.com",
    "phone": "+359 888 000 000",
    "birth_date": "1990-05-01",
    "citizenship": "BG",
    "notes": "Иска тиха стая",
}
COMPANY = {"kind": "company", "company_name": "Турист ООД", "eik": "123456786"}
IBAN = "BG80BNBG96611020345678"


def post(client, path, data=None):
    return client.post(f"{API}{path}/", data, format="json")


def patch(client, path, data):
    return client.patch(f"{API}{path}/", data, format="json")


def errors(response):
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


def create(client, path, data):
    response = post(client, path, data)
    assert response.status_code == 201, response.json()
    return response.json()


# --------------------------------------------------------------------------
# Clients
# --------------------------------------------------------------------------
def test_persons_and_companies_are_in_one_list(boss):
    person = create(boss, "clients", PERSON)
    create(boss, "clients", COMPANY)
    assert person["display_name"] == "Мария Иванова"
    assert person["eik"] is None
    names = [row["display_name"] for row in boss.get(f"{API}clients/").json()["results"]]
    assert names == ["Мария Иванова", "Турист ООД"]
    assert boss.get(f"{API}clients/", {"kind": "company"}).json()["count"] == 1
    assert boss.get(f"{API}clients/", {"search": "иванова"}).json()["count"] == 1


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({**PERSON, "last_name": ""}, "last_name"),
        ({**PERSON, "birth_date": str(timezone.localdate() + timedelta(days=2))}, "birth_date"),
        ({**PERSON, "citizenship": "QQ"}, "citizenship"),
        ({"kind": "company", "eik": "123456786"}, "company_name"),
        ({"kind": "company", "company_name": "Турист ООД"}, "eik"),
        ({**COMPANY, "eik": "123456789"}, "eik"),
        ({**COMPANY, "vat_number": "123"}, "vat_number"),
    ],
)
def test_client_rules(boss, data, field):
    assert field in errors(post(boss, "clients", data))


def test_company_number_is_unique_per_country(boss):
    create(boss, "clients", COMPANY)
    assert "eik" in errors(post(boss, "clients", COMPANY))
    create(boss, "clients", {**COMPANY, "country": "RO"})
    # Foreign companies and persons may have none; that is not a duplicate.
    for name in ("A", "B"):
        create(boss, "clients", {"kind": "company", "company_name": name, "country": "DE", "eik": ""})


def test_fields_of_the_other_kind_are_dropped(boss):
    person = create(boss, "clients", {**PERSON, "company_name": "X", "eik": "123456786"})
    assert person["company_name"] == ""
    assert person["eik"] is None
    company = create(boss, "clients", {**COMPANY, "first_name": "X", "birth_date": "1990-01-01"})
    assert company["first_name"] == ""
    assert company["birth_date"] is None


def test_marketing_consent_keeps_when_and_how(boss):
    client = create(boss, "clients", PERSON)
    path = f"clients/{client['id']}"
    assert client["marketing_consent_at"] is None
    assert "marketing_consent_source" in errors(patch(boss, path, {"marketing_consent": True}))

    consent = {"marketing_consent": True, "marketing_consent_source": "Формуляр на рецепция"}
    given = patch(boss, path, consent).json()["marketing_consent_at"]
    assert given is not None
    assert patch(boss, path, {"city": "Варна"}).json()["marketing_consent_at"] == given

    withdrawn = patch(boss, path, {"marketing_consent": False}).json()
    assert withdrawn["marketing_consent_at"] is None
    assert withdrawn["marketing_consent_source"] == ""


# --------------------------------------------------------------------------
# Personal data
# --------------------------------------------------------------------------
def test_anonymizing_removes_the_data_everywhere(boss):
    created = create(boss, "clients", {**PERSON, "city": "Варна", "address": "ул. Роза 1"})
    path = f"clients/{created['id']}"
    patch(boss, path, {"last_name": "Петрова"})

    response = post(boss, f"{path}/anonymize")
    assert response.status_code == 200
    assert response.json()["is_anonymized"] is True

    client = Client.objects.get()
    everything = str(list(Client.objects.values())) + str(list(Client.history.values()))
    everything += str(list(AuditEvent.objects.filter(event_type="clients.anonymized").values()))
    for secret in (
        "Мария",
        "Иванова",
        "Петрова",
        "maria@",
        "+359 888 000 000",
        "date(1990",
        "тиха",
        "Варна",
        "Роза",
    ):
        assert secret not in everything, secret
    assert client.citizenship == "BG"
    assert client.history.count() == 1

    assert post(boss, f"{path}/anonymize").json()["error"]["code"] == "client_anonymized"
    assert patch(boss, path, {"first_name": "Мария"}).status_code == 409


def test_deleted_client_can_be_anonymized_but_a_company_cannot(boss):
    person = create(boss, "clients", PERSON)
    assert boss.delete(f"{API}clients/{person['id']}/").status_code == 204
    assert post(boss, f"clients/{person['id']}/anonymize").status_code == 200
    company = create(boss, "clients", COMPANY)
    response = post(boss, f"clients/{company['id']}/anonymize")
    assert response.json()["error"]["code"] == "client_not_person"


def test_export_contains_everything_and_is_logged(boss):
    client = create(boss, "clients", PERSON)
    patch(boss, f"clients/{client['id']}", {"last_name": "Петрова"})
    data = post(boss, f"clients/{client['id']}/export-data").json()
    assert data["client"]["email"] == "maria@example.com"
    assert data["history"][0]["changes"] == [{"field": "last_name", "old": "Иванова", "new": "Петрова"}]
    event = AuditEvent.objects.get(event_type="clients.data_exported")
    assert event.target_id == client["id"]


def test_rights(boss, make_manager):
    client = create(boss, "clients", PERSON)
    url = f"clients/{client['id']}"
    reception = client_for(make_manager("r@example.com", codes=["clients.view", "clients.manage"]))
    buyer = client_for(make_manager("b@example.com", codes=["suppliers.view", "suppliers.manage"]))

    assert patch(reception, url, {"city": "Варна"}).status_code == 200
    assert post(reception, f"{url}/anonymize").status_code == 403
    assert post(reception, f"{url}/export-data").status_code == 403
    assert reception.get(f"{API}suppliers/").status_code == 403
    assert buyer.get(f"{API}clients/").status_code == 403
    assert buyer.get(f"{API}suppliers/").status_code == 200


# --------------------------------------------------------------------------
# Suppliers
# --------------------------------------------------------------------------
@pytest.fixture
def supplier():
    return Supplier.objects.create(name="Пекарна", eik="123456786")


def test_supplier_rules(boss):
    category = SupplierCategory.objects.get(name="Храни и напитки")
    data = {"name": "Пекарна", "eik": "123 456 786", "category": str(category.public_id)}
    created = create(boss, "suppliers", {**data, "payment_term_days": 14})
    assert created["eik"] == "123456786"
    assert "eik" in errors(post(boss, "suppliers", data))
    assert "eik" in errors(post(boss, "suppliers", {"name": "X", "eik": "1"}))
    # A craftsman without a company number; also a client with the same number is another list.
    create(boss, "suppliers", {"name": "Майстор Иван"})
    create(boss, "clients", COMPANY)
    assert boss.delete(f"{API}supplier-categories/{category.public_id}/").status_code == 409


def test_supplier_contacts_and_accounts(boss, supplier):
    other = Supplier.objects.create(name="Друг")
    owner = {"supplier": str(supplier.public_id)}
    create(boss, "supplier-contacts", {**owner, "name": "Петър", "phone": "0888"})
    account = {**owner, "bank_name": "БНБ", "iban": "BG80 BNBG 9661 1020 3456 78"}
    assert create(boss, "supplier-bank-accounts", account)["iban"] == IBAN
    assert "iban" in errors(post(boss, "supplier-bank-accounts", account))
    assert "iban" in errors(post(boss, "supplier-bank-accounts", {**account, "iban": "BG1"}))
    # Two suppliers may really be paid to one account.
    create(boss, "supplier-bank-accounts", {**account, "supplier": str(other.public_id)})

    listed = boss.get(f"{API}supplier-contacts/", {"supplier": str(other.public_id)})
    assert listed.json()["count"] == 0
    assert boss.get(f"{API}suppliers/", {"search": "петър"}).json()["count"] == 1
    assert boss.delete(f"{API}suppliers/{supplier.public_id}/").status_code == 204
    assert SupplierBankAccount.objects.filter(supplier=supplier).exists()
