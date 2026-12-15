"""Invoices: calculation, numbering, issuing, notes, advances and rights."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.catalog.models import HotelService, Service, ServiceCategory, ServicePrice, Unit
from apps.conftest import client_for
from apps.core.exceptions import ConflictError
from apps.invoicing.calculation import calculate
from apps.invoicing.models import Invoice, InvoiceLine, LineKind, TouristTaxRate
from apps.nomenclatures.models import PaymentMethod, VatCategory
from apps.organizations.models import BankAccount, InvoiceBook, Outlet, PropertyOperator
from apps.parties.services import anonymize_client
from apps.reservations.models import Payment, ReservedRoom
from apps.reservations.tests.conftest import book, double, maria, plan, rooms  # noqa: F401
from apps.reservations.tests.helpers import API, code, day, errors, patch, post

D = Decimal
pytestmark = pytest.mark.django_db


@pytest.fixture
def nights_vat():
    return VatCategory.objects.get(is_accommodation=True)


@pytest.fixture
def seller(alpha, hotel):
    """Registered for VAT, with an address, and runs the accommodation in the hotel."""
    alpha.vat_number, alpha.address, alpha.city = "BG123456786", "ул. Морска 1", "Варна"
    alpha.name_latin = "Alpha Ltd"
    alpha.save()
    PropertyOperator.objects.create(
        property=hotel,
        company=alpha,
        activity="accommodation",
        valid_from=timezone.localdate() - timedelta(days=365),
    )
    BankAccount.objects.create(
        company=alpha, bank_name="Банка", iban="BG80BNBG96611020345678", bic="BNBGBGSD", is_default=True
    )
    return alpha


@pytest.fixture
def invoice_book(seller):
    return InvoiceBook.objects.create(
        company=seller, name="Основен", start_number=1, end_number=100, next_number=1
    )


@pytest.fixture
def buyer(maria):  # noqa: F811
    maria.address, maria.city = "ул. Роза 5", "София"
    maria.save()
    return maria


@pytest.fixture
def tourist_tax(hotel):
    return TouristTaxRate.objects.create(
        property=hotel, amount="0.77", valid_from=timezone.localdate() - timedelta(days=365)
    )


@pytest.fixture
def stay(boss, buyer, seller, invoice_book, book):  # noqa: F811
    """Two nights by 100 for two people, in the past, so that the tax event has come."""
    reservation = book(boss)
    today = timezone.localdate()
    reserved = ReservedRoom.objects.get()
    for number, night in enumerate(reserved.nights.order_by("day")):
        night.day = today - timedelta(days=2 - number)
        night.save()
    reserved.arrival, reserved.departure = today - timedelta(days=2), today
    reserved.save()
    return reservation


def from_stay(client, stay, status=201, **data):
    response = post(client, "invoices/from-reservation", {"reservation": stay["id"], **data})
    assert response.status_code == status, response.json()
    return response.json()


def issue(client, invoice, book=None, status=200, **data):  # noqa: F811
    if book:
        data["book"] = str(book.public_id)
    response = post(client, f"invoices/{invoice['id']}/issue", data)
    assert response.status_code == status, response.json()
    return response.json()


def note(client, invoice, kind="credit_note", status=201):
    response = post(client, f"invoices/{invoice['id']}/note", {"kind": kind, "reason": "Грешна цена"})
    assert response.status_code == status, response.json()
    return response.json()


def line(category, price, **extra):
    return {
        "description": "Паркинг",
        "quantity": "1",
        "unit_price": price,
        "vat_category": str(category.public_id),
        **extra,
    }


# --------------------------------------------------------------------------
# Calculation
# --------------------------------------------------------------------------
def make_lines(*items):
    return [
        InvoiceLine(quantity=D(quantity), unit_price=D(price), vat_rate=D(rate), kind=kind, unit=Unit.PIECE)
        for quantity, price, rate, kind in items
    ]


def test_vat_is_taken_out_of_the_price_and_the_sum_is_exact():
    lines = make_lines(*[("1", "0.10", "20", LineKind.OTHER)] * 3, ("1", "109", "9", LineKind.OTHER))
    calculate(lines)
    assert sum(item.net for item in lines[:3]) == D("0.25")  # 0.30 / 1.20, not 3 x 0.08
    assert (lines[3].net, lines[3].vat) == (D("100.00"), D("9.00"))
    assert all(item.net + item.vat == item.gross for item in lines)


def test_tourist_tax_keeps_its_exact_amount():
    lines = make_lines(
        ("1", "33.33", "9", LineKind.ACCOMMODATION),
        ("3", "0.5450", "9", LineKind.TOURIST_TAX),
        ("3", "0.5450", "9", LineKind.TOURIST_TAX),
    )
    calculate(lines)
    assert [item.net for item in lines[1:]] == [D("1.50"), D("1.50")]


def test_advance_that_covers_everything_leaves_nothing():
    lines = make_lines(("1", "200", "9", LineKind.OTHER), ("1", "-200", "9", LineKind.ADVANCE))
    calculate(lines)
    assert sum(item.net for item in lines) == sum(item.vat for item in lines) == 0


# --------------------------------------------------------------------------
# Drafts from a reservation
# --------------------------------------------------------------------------
def test_draft_has_the_stay_and_the_tourist_tax_and_the_agreed_total(boss, stay, tourist_tax):
    draft = from_stay(boss, stay)
    nights, tax = draft["lines"]
    assert (draft["state"], draft["full_number"], draft["total"]) == ("draft", "", "200.00")
    assert nights["kind"] == "accommodation" and nights["quantity"] == "2.00"
    assert "Нощувк" in nights["description"] and "Accommodation" in nights["translations"]["en"]
    # 2 people x 2 nights x 0.77, without VAT, as the municipality sets it
    assert (tax["kind"], tax["quantity"], tax["net"]) == ("tourist_tax", "4.00", "3.08")
    assert D(nights["net"]) + D(tax["net"]) == D(draft["net"]) == D("183.49")


def test_the_same_stay_is_not_invoiced_twice(boss, stay):
    draft = from_stay(boss, stay)
    assert from_stay(boss, stay, status=409)["error"]["code"] == "all_invoiced"
    assert boss.delete(f"{API}invoices/{draft['id']}/").status_code == 204
    from_stay(boss, stay)


def test_company_without_vat_number_charges_no_vat(boss, stay, seller, invoice_book):
    seller.vat_number = ""
    seller.save()
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    assert (invoice["net"], invoice["vat"], invoice["total"]) == ("200.00", "0.00", "200.00")
    assert "113, ал. 9" in invoice["vat_totals"][0]["ground"]


def test_no_company_runs_the_hotel(boss, stay):
    PropertyOperator.objects.all().update(activity="spa")
    response = post(boss, "invoices/from-reservation", {"reservation": stay["id"]})
    assert "company" in errors(response)


# --------------------------------------------------------------------------
# Issuing
# --------------------------------------------------------------------------
def test_issuing_gives_consecutive_numbers_and_copies_the_parties(boss, stay, invoice_book, seller, buyer):
    issued = issue(boss, from_stay(boss, stay), invoice_book)
    assert (issued["full_number"], issued["state"]) == ("0000000001", "issued")
    assert issued["issued_by"] == "Boss Hotel"
    second = post(
        boss,
        "invoices",
        {
            "company": str(seller.public_id),
            "client": str(buyer.public_id),
            "tax_event_on": day(0),
            "lines": [line(VatCategory.objects.get(name="Стандартна ставка"), "12")],
        },
    ).json()
    assert issue(boss, second, invoice_book)["full_number"] == "0000000002"

    buyer.last_name = "Петрова"
    buyer.save()
    again = boss.get(f"{API}invoices/{issued['id']}/").json()
    assert again["recipient_name"] == "Мария Иванова"
    assert AuditEvent.objects.filter(event_type="invoices.issued").count() == 2


def test_issued_document_cannot_be_changed_or_deleted(boss, stay, invoice_book):
    issued = issue(boss, from_stay(boss, stay), invoice_book)
    assert code(patch(boss, f"invoices/{issued['id']}", {"remarks": "x"})) == "wrong_state"
    assert code(boss.delete(f"{API}invoices/{issued['id']}/")) == "invoice_issued"
    issue(boss, issued, invoice_book, status=409)


def test_refused_issue_takes_no_number(boss, stay, invoice_book, buyer):
    draft = from_stay(boss, stay)
    buyer.city = ""
    buyer.save()
    assert issue(boss, draft, invoice_book, status=409)["error"]["code"] == "client_incomplete"
    invoice_book.refresh_from_db()
    assert (invoice_book.next_number, invoice_book.last_issued_on) == (1, None)


def test_dates_go_up_with_the_numbers(boss, stay, invoice_book):
    draft = from_stay(boss, stay)
    issue(boss, draft, invoice_book, status=400, issued_on=day(1))
    InvoiceBook.objects.update(last_issued_on=timezone.localdate())
    patch(boss, f"invoices/{draft['id']}", {"tax_event_on": day(-3)})
    response = post(
        boss, f"invoices/{draft['id']}/issue", {"book": str(invoice_book.public_id), "issued_on": day(-1)}
    )
    assert "issued_on" in errors(response)


def test_tax_event_in_the_future_needs_an_advance_invoice(boss, stay, invoice_book):
    draft = from_stay(boss, stay)
    patch(boss, f"invoices/{draft['id']}", {"tax_event_on": day(2)})
    issue(boss, draft, invoice_book, status=400)


def test_used_up_inactive_or_foreign_book(boss, stay, invoice_book, beta):
    draft = from_stay(boss, stay)
    issue(boss, draft, status=400)
    foreign = InvoiceBook.objects.create(
        company=beta, name="Друг", start_number=1, end_number=5, next_number=1
    )
    issue(boss, draft, foreign, status=400)
    InvoiceBook.objects.filter(pk=invoice_book.pk).update(next_number=101)
    assert issue(boss, draft, invoice_book, status=409)["error"]["code"] == "book_used_up"
    InvoiceBook.objects.filter(pk=invoice_book.pk).update(next_number=1, is_active=False)
    assert issue(boss, draft, invoice_book, status=409)["error"]["code"] == "book_not_active"


def test_books_of_the_company_for_this_hotel(boss, stay, invoice_book, seller, beta, hotel, other_hotel):
    def add(name, start, **extra):
        values = {"company": seller, "start_number": start, "end_number": start + 9, "next_number": start}
        InvoiceBook.objects.create(name=name, **{**values, **extra})

    add("За хотела", 200, property=hotel)
    add("За другия", 300, property=other_hotel)
    add("Чужд", 400, company=beta)
    add("Свършил", 500, next_number=510)
    add("Спрян", 600, is_active=False)
    books = boss.get(f"{API}invoices/{from_stay(boss, stay)['id']}/books/").json()
    assert [item["name"] for item in books] == ["За хотела", "Основен"]


def test_next_number_is_fixed_after_the_first_document(boss, stay, invoice_book):
    path = f"invoice-books/{invoice_book.public_id}"
    assert patch(boss, path, {"next_number": 10}).status_code == 200
    assert issue(boss, from_stay(boss, stay), invoice_book)["full_number"] == "0000000010"
    assert "next_number" in errors(patch(boss, path, {"next_number": 5}))
    assert patch(boss, path, {"name": "Рецепция"}).status_code == 200


def test_line_without_vat_needs_a_ground(boss, stay, invoice_book):
    draft = from_stay(boss, stay)
    exempt = VatCategory.objects.get(name="Освободени доставки")
    patch(boss, f"invoices/{draft['id']}", {"lines": [line(exempt, "10")]})
    assert issue(boss, draft, invoice_book, status=409)["error"]["code"] == "no_vat_ground"
    exempt.legal_ground = "чл. 46 от ЗДДС"
    exempt.save()
    assert issue(boss, draft, invoice_book)["vat_totals"][0]["ground"] == "чл. 46 от ЗДДС"


# --------------------------------------------------------------------------
# Proforma
# --------------------------------------------------------------------------
def test_proforma_has_its_own_numbers_and_becomes_an_invoice(boss, stay, invoice_book):
    proforma = issue(boss, from_stay(boss, stay, kind="proforma"))
    assert proforma["full_number"] == "0000000001"
    draft = post(boss, f"invoices/{proforma['id']}/to-invoice").json()
    assert (draft["kind"], draft["total"]) == ("invoice", "200.00")
    assert issue(boss, draft, invoice_book)["full_number"] == "0000000001"
    from_stay(boss, stay, status=409)


# --------------------------------------------------------------------------
# Advances
# --------------------------------------------------------------------------
def advance(client, stay, book, amount="50"):  # noqa: F811
    return issue(client, from_stay(client, stay, advance_amount=amount), book)


def test_advance_takes_the_date_of_the_payment_and_is_deducted(boss, stay, invoice_book):
    Payment.objects.create(
        reservation=ReservedRoom.objects.get().reservation,
        paid_on=timezone.localdate() - timedelta(days=1),
        amount="50",
        method=PaymentMethod.objects.first(),
    )
    paid = advance(boss, stay, invoice_book)
    assert (paid["is_advance"], paid["tax_event_on"], paid["total"]) == (True, day(-1), "50.00")
    final = from_stay(boss, stay)
    assert (final["lines"][-1]["gross"], final["total"]) == ("-50.00", "150.00")
    assert final["lines"][-1]["net"] == f"-{paid['net']}"
    assert paid["full_number"] in final["lines"][-1]["description"]
    issue(boss, final, invoice_book)
    response = post(boss, f"invoices/{paid['id']}/cancel", {"reason": "Грешка"})
    assert code(response) == "advance_used"


def test_advance_is_not_deducted_twice(boss, stay, invoice_book):
    advance(boss, stay, invoice_book)
    first = from_stay(boss, stay)
    copied = {
        key: first["lines"][-1][key]
        for key in ("kind", "description", "quantity", "unit_price", "vat_category", "advance_invoice")
    }
    nights = VatCategory.objects.get(is_accommodation=True)
    second = post(
        boss,
        "invoices",
        {
            "company": first["company"],
            "client": first["client"],
            "reservation": stay["id"],
            "tax_event_on": day(0),
            "lines": [line(nights, "80"), copied],
        },
    )
    assert second.status_code == 201, second.json()
    issue(boss, first, invoice_book)
    assert issue(boss, second.json(), invoice_book, status=409)["error"]["code"] == "advance_used"


def test_full_advance_leaves_nothing_to_pay(boss, stay, invoice_book):
    advance(boss, stay, invoice_book, "200")
    final = issue(boss, from_stay(boss, stay), invoice_book)
    assert (final["net"], final["vat"], final["total"]) == ("0.00", "0.00", "0.00")
    from_stay(boss, stay, status=409)


# --------------------------------------------------------------------------
# Notes and cancellation
# --------------------------------------------------------------------------
def test_credit_note_takes_the_next_number_and_frees_the_stay(boss, stay, invoice_book):
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    credit = note(boss, invoice)
    assert credit["corrects"]["full_number"] == "0000000001" and credit["total"] == "200.00"
    credit = issue(boss, credit, invoice_book)
    assert (credit["full_number"], credit["signed_total"]) == ("0000000002", "-200.00")
    assert boss.get(f"{API}invoices/{invoice['id']}/").json()["corrected_total"] == "0.00"
    from_stay(boss, stay)


def test_credit_note_is_not_for_more_than_is_left(boss, stay, invoice_book):
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    first, second = note(boss, invoice), note(boss, invoice)
    issue(boss, first, invoice_book)
    assert issue(boss, second, invoice_book, status=409)["error"]["code"] == "credit_too_big"


def test_note_keeps_the_rate_and_the_parties_of_the_invoice(boss, stay, invoice_book, nights_vat, beta):
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    nights_vat.rates.create(rate="20", valid_from=timezone.localdate() + timedelta(days=-1))
    Invoice.objects.filter(number=1).update(tax_event_on=timezone.localdate() - timedelta(days=5))
    credit = note(boss, invoice)
    assert credit["lines"][0]["vat_rate"] == "9.00"
    patch(boss, f"invoices/{credit['id']}", {"company": str(beta.public_id)})
    assert boss.get(f"{API}invoices/{credit['id']}/").json()["company"] == invoice["company"]


def test_credited_advance_is_not_deducted(boss, stay, invoice_book):
    issue(boss, note(boss, advance(boss, stay, invoice_book)), invoice_book)
    assert from_stay(boss, stay)["total"] == "200.00"


def test_debit_note_starts_empty(boss, stay, invoice_book, nights_vat):
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    debit = note(boss, invoice, "debit_note")
    assert debit["lines"] == []
    issue(boss, debit, invoice_book, status=409)
    patch(boss, f"invoices/{debit['id']}", {"lines": [line(nights_vat, "20")]})
    issue(boss, debit, invoice_book)
    assert boss.get(f"{API}invoices/{invoice['id']}/").json()["corrected_total"] == "220.00"


def test_cancelled_document_keeps_its_number(boss, stay, invoice_book):
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    note_draft = note(boss, invoice)
    path = f"invoices/{invoice['id']}/cancel"
    assert code(post(boss, path, {"reason": "Грешен клиент"})) == "has_notes"
    boss.delete(f"{API}invoices/{note_draft['id']}/")
    cancelled = post(boss, path, {"reason": "Грешен клиент"}).json()
    assert (cancelled["state"], cancelled["full_number"]) == ("cancelled", "0000000001")
    assert issue(boss, from_stay(boss, stay), invoice_book)["full_number"] == "0000000002"


# --------------------------------------------------------------------------
# PDF
# --------------------------------------------------------------------------
@pytest.mark.parametrize("language", ["bg", "en"])
def test_pdf(boss, stay, invoice_book, tourist_tax, language):
    draft = from_stay(boss, stay)
    path = f"{API}invoices/{draft['id']}/pdf/?language={language}"
    assert boss.get(path).content.startswith(b"%PDF")
    patch(boss, f"invoices/{draft['id']}", {"remarks": "<b>5 < 6 & 7"})
    issue(boss, draft, invoice_book)
    response = boss.get(path)
    assert response["Content-Type"] == "application/pdf"
    assert "0000000001" in response["Content-Disposition"]
    assert response.content.startswith(b"%PDF")


# --------------------------------------------------------------------------
# Rights and personal data
# --------------------------------------------------------------------------
def test_rights(boss, stay, invoice_book, make_manager, seller, beta, hotel):
    draft = from_stay(boss, stay)
    codes = ["invoices.view", "invoices.manage"]
    clerk = client_for(make_manager("clerk@example.com", companies=[seller], properties=[hotel], codes=codes))
    issue(clerk, draft, invoice_book, status=403)
    issue(boss, draft, invoice_book)
    assert post(clerk, f"invoices/{draft['id']}/cancel", {"reason": "x"}).status_code == 403
    stranger = client_for(make_manager("other@example.com", companies=[beta], codes=codes))
    assert stranger.get(f"{API}invoices/").json()["count"] == 0
    assert stranger.get(f"{API}invoices/{draft['id']}/pdf/").status_code == 404


def test_anonymizing_keeps_the_issued_invoices(boss, seller, buyer, invoice_book, nights_vat):
    data = {
        "company": str(seller.public_id),
        "client": str(buyer.public_id),
        "tax_event_on": day(0),
        "lines": [line(nights_vat, "109")],
    }
    draft = post(boss, "invoices", data).json()
    with pytest.raises(ConflictError):
        anonymize_client(buyer)
    issue(boss, draft, invoice_book)
    buyer.refresh_from_db()
    anonymize_client(buyer)
    assert Invoice.objects.get().recipient["name"] == "Мария Иванова"


def test_only_one_category_is_for_the_nights(boss, nights_vat):
    other = VatCategory.objects.get(name="Стандартна ставка")
    patch(boss, f"vat-categories/{other.public_id}", {"is_accommodation": True})
    nights_vat.refresh_from_db()
    assert not nights_vat.is_accommodation


def test_tourist_tax_rate_once_per_day(boss, hotel, tourist_tax):
    data = {"property": str(hotel.public_id), "amount": "1", "valid_from": str(tourist_tax.valid_from)}
    assert "valid_from" in errors(post(boss, "tourist-tax-rates", data))
    assert post(boss, "tourist-tax-rates", {**data, "valid_from": day(1)}).status_code == 201


# --------------------------------------------------------------------------
# Services and penalties
# --------------------------------------------------------------------------
def sell(hotel, company, name):
    service = Service.objects.create(
        name=name,
        category=ServiceCategory.objects.first(),
        vat_category=VatCategory.objects.get(name="Стандартна ставка"),
    )
    outlet = Outlet.objects.create(property=hotel, company=company, name=name, outlet_type="other")
    offer = HotelService.objects.create(service=service, outlet=outlet)
    ServicePrice.objects.create(
        hotel_service=offer, price=10, valid_from=timezone.localdate() - timedelta(days=9)
    )
    return offer


def charge(client, reservation, offer):
    data = {"reservation": reservation["id"], "hotel_service": str(offer.public_id), "day": day(-1)}
    response = post(client, "charges", data)
    assert response.status_code == 201, response.json()
    return response.json()


def test_services_go_to_the_company_that_sells_them(boss, stay, seller, beta, hotel):
    parking = charge(boss, stay, sell(hotel, seller, "Паркинг"))
    charge(boss, stay, sell(hotel, beta, "Масаж"))

    hotel_invoice = from_stay(boss, stay)
    assert [item["description"][:7] for item in hotel_invoice["lines"]] == ["Нощувки", "Паркинг"]
    assert (hotel_invoice["lines"][1]["charge"], hotel_invoice["total"]) == (parking["id"], "210.00")
    spa_invoice = from_stay(boss, stay, company=str(beta.public_id))
    assert [item["description"] for item in spa_invoice["lines"]] == ["Масаж"]
    assert code(post(boss, "invoices/from-reservation", {"reservation": stay["id"]})) == "all_invoiced"
    # It is in a draft: cancelled only after the draft is changed.
    response = post(boss, f"charges/{parking['id']}/cancel", {"reason": "Грешка"})
    assert code(response) == "charge_invoiced"
    assert boss.get(f"{API}charges/{parking['id']}/").json()["is_invoiced"] is True


def test_penalty_is_invoiced_without_vat(boss, stay, invoice_book):
    assert post(boss, f"reservations/{stay['id']}/cancel", {"reason": "Не дойде"}).status_code == 200
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    (penalty,) = invoice["lines"]
    assert (penalty["vat_rate"], penalty["vat_ground"], invoice["total"]) == (
        "0.00",
        "чл. 26, ал. 2 от ЗДДС",
        "100.00",
    )
    # Returned with a credit note, it can be invoiced again.
    credit = note(boss, invoice)
    issue(boss, credit, invoice_book)
    assert from_stay(boss, stay)["total"] == "100.00"
