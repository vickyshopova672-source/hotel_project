import pytest

from apps.conftest import client_for
from apps.nomenclatures.models import Country
from apps.organizations.models import BankAccount, Company, InvoiceBook, UserAccess

pytestmark = pytest.mark.django_db

COMPANIES = "/api/v1/companies/"
ACCOUNTS = "/api/v1/bank-accounts/"
BOOKS = "/api/v1/invoice-books/"


def details(response) -> dict:
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


def code(response) -> str:
    return response.json()["error"]["code"]


# --------------------------------------------------------------------------
# Companies
# --------------------------------------------------------------------------
def test_create_company_normalizes_identifiers(boss, superadmin):
    response = boss.post(
        COMPANIES, {"name": "Алфа ООД", "eik": " 123 456 786 ", "vat_number": "bg 123456786"}, format="json"
    )
    assert response.status_code == 201, response.json()
    company = Company.objects.get()
    assert (company.eik, company.vat_number, company.country) == ("123456786", "BG123456786", "BG")
    assert company.created_by == superadmin


def test_company_validation(boss, alpha):
    assert details(boss.post(COMPANIES, {"name": "X", "eik": "123456789"}, format="json")).keys() == {"eik"}
    assert details(boss.post(COMPANIES, {"name": "X", "eik": alpha.eik}, format="json")).keys() == {"eik"}
    bad_vat = {"name": "X", "eik": "100000001", "vat_number": "BG1"}
    assert details(boss.post(COMPANIES, bad_vat, format="json")).keys() == {"vat_number"}
    foreign = {"name": "X", "eik": "HRB 12345", "country": "DE"}
    assert boss.post(COMPANIES, foreign, format="json").status_code == 201


def test_company_in_use_cannot_be_deleted(boss, alpha, make_user):
    book = InvoiceBook.objects.create(company=alpha, name="1", start_number=1, end_number=9, next_number=1)
    url = f"{COMPANIES}{alpha.public_id}/"
    response = boss.delete(url)
    assert code(response) == "protected"
    assert response.json()["error"]["details"]["dependents"][0]["model"] == "organizations.invoicebook"

    boss.delete(f"{BOOKS}{book.public_id}/")
    employee = make_user()
    UserAccess.objects.create(user=employee, employer=alpha)
    assert code(boss.delete(url)) == "company_has_employees"

    # A deleted user is no longer an employee.
    assert boss.delete(f"/api/v1/users/{employee.public_id}/").status_code == 204
    assert boss.delete(url).status_code == 204


# --------------------------------------------------------------------------
# Bank accounts
# --------------------------------------------------------------------------
def add_account(client, company, iban, **extra):
    return client.post(
        ACCOUNTS,
        {"company": str(company.public_id), "bank_name": "Bank", "iban": iban, **extra},
        format="json",
    )


def test_exactly_one_default_account(boss, alpha):
    first = add_account(boss, alpha, "BG80 BNBG 9661 1020 3456 78").json()
    assert (first["iban"], first["is_default"], first["currency"]) == ("BG80BNBG96611020345678", True, "EUR")

    second = add_account(boss, alpha, "DE89370400440532013000", is_default=True).json()
    assert second["is_default"] is True
    assert BankAccount.objects.get(is_default=True).iban == "DE89370400440532013000"

    # The only default cannot simply be unticked.
    url = f"{ACCOUNTS}{second['id']}/"
    assert boss.patch(url, {"is_default": False}, format="json").json()["is_default"] is True

    # A restored former default does not push out the current one.
    boss.delete(url)
    boss.patch(f"{ACCOUNTS}{first['id']}/", {"is_default": True}, format="json")
    assert boss.post(f"{url}restore/").json()["is_default"] is False


def test_account_validation(boss, alpha, beta):
    assert details(add_account(boss, alpha, "BG00BNBG96611020345678")).keys() == {"iban"}
    add_account(boss, alpha, "DE89370400440532013000")
    assert details(add_account(boss, beta, "DE89 3704 0044 0532 0130 00")).keys() == {"iban"}


def test_parent_company_cannot_be_changed(boss, alpha, beta):
    account = add_account(boss, alpha, "DE89370400440532013000").json()
    response = boss.patch(
        f"{ACCOUNTS}{account['id']}/", {"company": str(beta.public_id), "bank_name": "New"}, format="json"
    )
    assert response.json()["company"] == str(alpha.public_id)
    assert response.json()["bank_name"] == "New"


# --------------------------------------------------------------------------
# Invoice books
# --------------------------------------------------------------------------
def add_book(client, company, start, end, name=None, **extra):
    payload = {
        "company": str(company.public_id),
        "name": name or f"{start}-{end}",
        "start_number": start,
        "end_number": end,
        **extra,
    }
    return client.post(BOOKS, payload, format="json")


def test_book_starts_from_its_first_number(boss, alpha, hotel):
    response = add_book(boss, alpha, 1, 1000, property=str(hotel.public_id))
    assert response.status_code == 201, response.json()
    assert response.json()["next_number"] == 1
    assert response.json()["property_name"] == "Hotel Rila"


@pytest.mark.parametrize(("start", "end"), [(1, 100), (200, 300), (100, 100), (120, 130), (50, 500)])
def test_overlapping_books_are_refused(boss, alpha, start, end):
    add_book(boss, alpha, 100, 200, name="Main")
    message = details(add_book(boss, alpha, start, end))["start_number"][0]
    assert "Main" in message and "0000000100" in message


def test_neighbouring_books_and_other_companies_are_fine(boss, alpha, beta):
    add_book(boss, alpha, 100, 200)
    assert add_book(boss, alpha, 201, 300).status_code == 201
    assert add_book(boss, alpha, 1, 99).status_code == 201
    assert add_book(boss, beta, 100, 200).status_code == 201


def test_book_can_be_edited_without_clashing_with_itself(boss, alpha):
    book = add_book(boss, alpha, 100, 200).json()
    url = f"{BOOKS}{book['id']}/"
    assert boss.patch(url, {"end_number": 250, "next_number": 251}, format="json").status_code == 200
    add_book(boss, alpha, 251, 300)
    assert details(boss.patch(url, {"end_number": 260}, format="json")).keys() == {"start_number"}


def test_book_range_validation(boss, alpha):
    assert details(add_book(boss, alpha, 0, 10)).keys() == {"start_number"}
    assert details(add_book(boss, alpha, 10, 9)).keys() == {"end_number"}
    assert details(add_book(boss, alpha, 1, 10_000_000_000)).keys() == {"end_number"}
    assert details(add_book(boss, alpha, 1, 10, next_number=12)).keys() == {"next_number"}


def test_used_book_cannot_be_deleted(boss, alpha):
    book = add_book(boss, alpha, 1, 100, next_number=5).json()
    assert code(boss.delete(f"{BOOKS}{book['id']}/")) == "invoice_book_used"


def test_deleted_book_is_not_restored_over_a_new_one(boss, alpha):
    url = f"{BOOKS}{add_book(boss, alpha, 1, 100, name='old').json()['id']}/"
    assert boss.delete(url).status_code == 204
    add_book(boss, alpha, 50, 150, name="new")
    assert details(boss.post(f"{url}restore/")).keys() == {"start_number"}


# --------------------------------------------------------------------------
# Scope
# --------------------------------------------------------------------------
def test_limited_user_works_only_with_own_companies(make_manager, boss, alpha, beta):
    add_book(boss, alpha, 1, 10)
    add_book(boss, beta, 1, 10)
    client = client_for(make_manager(employer=alpha))

    assert [c["name"] for c in client.get(COMPANIES).json()["results"]] == ["Alpha"]
    assert client.get(BOOKS).json()["count"] == 1
    assert client.get(BOOKS, {"company": str(beta.public_id)}).json()["count"] == 0
    assert client.patch(f"{COMPANIES}{beta.public_id}/", {"name": "X"}, format="json").status_code == 404
    assert details(add_book(client, beta, 20, 30)).keys() == {"company"}
    assert code(client.post(COMPANIES, {"name": "N", "eik": "100000001"}, format="json")) == (
        "full_access_required"
    )


def test_options_need_no_module_permission_but_respect_the_scope(make_manager, alpha, beta):
    client = client_for(make_manager(companies=[beta], codes=[]))
    assert client.get(COMPANIES).status_code == 403
    assert client.get(f"{COMPANIES}options/").json() == [
        {"id": str(beta.public_id), "name": "Beta", "is_active": True}
    ]


def test_country_and_currency_come_from_the_nomenclatures(boss, alpha):
    unknown = boss.post("/api/v1/companies/", {"name": "X", "eik": "1", "country": "ZZ"}, format="json")
    assert "country" in unknown.json()["error"]["details"]

    account = {"company": str(alpha.public_id), "bank_name": "BNB", "iban": "BG80BNBG96611020345678"}
    response = boss.post("/api/v1/bank-accounts/", {**account, "currency": "BGN"}, format="json")
    assert "currency" in response.json()["error"]["details"]  # inactive


def test_deactivated_country_does_not_block_existing_companies(boss, alpha):
    Country.objects.filter(code="BG").update(is_active=False)
    response = boss.patch(f"/api/v1/companies/{alpha.public_id}/", {"city": "Sofia"}, format="json")
    assert response.status_code == 200
