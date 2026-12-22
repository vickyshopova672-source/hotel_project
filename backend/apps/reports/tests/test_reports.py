"""Reports: the numbers, the rights, the chosen period and the Excel file."""

from datetime import date, timedelta
from io import BytesIO

import pytest
from django.utils import timezone
from openpyxl import load_workbook

from apps.conftest import client_for
from apps.invoicing.tests.test_invoicing import (  # noqa: F401
    buyer,
    charge,
    from_stay,
    invoice_book,
    issue,
    note,
    sell,
    seller,
    stay,
    tourist_tax,
)
from apps.nomenclatures.models import PaymentMethod
from apps.reservations.models import Guest, Payment, Reservation, ReservedRoom, Status
from apps.reservations.tests.conftest import book, double, maria, plan, rooms  # noqa: F401
from apps.reservations.tests.helpers import API, D, code, day, errors, post
from apps.rooms.models import RoomOutage

pytestmark = pytest.mark.django_db


def report(client, name, subject, status=200, start=-2, end=0, **extra):
    kind = "company" if name == "invoices" else "property"
    query = {kind: str(subject.public_id), "date_from": day(start), "date_to": day(end), **extra}
    response = client.get(f"{API}reports/{name}/", query)
    assert response.status_code == status, response.json()
    return response.json()


def cells(table):
    return [row["cells"] for row in table["rows"]]


def pay(number, amount, *, is_refund=False, when=0):
    return Payment.objects.create(
        reservation=Reservation.objects.get(number=number),
        paid_on=timezone.localdate() + timedelta(days=when),
        amount=amount,
        is_refund=is_refund,
        method=PaymentMethod.objects.order_by("id").first(),
    )


# --------------------------------------------------------------------------
# The day
# --------------------------------------------------------------------------
def test_the_day(boss, hotel, book, rooms):  # noqa: F811
    book(boss, {"arrival": day(0), "departure": day(2), "room": str(rooms[0].public_id)})
    ReservedRoom.objects.update(children_ages=[5])
    book(boss, {"arrival": day(3), "departure": day(4)})
    meal_plan = ReservedRoom.objects.first().rate_plan.meal_plan
    meal_plan.breakfast, meal_plan.lunch, meal_plan.dinner = True, False, True
    meal_plan.save()

    arriving, departing, staying, meals = report(boss, "daily", hotel, start=0)
    (row,) = cells(arriving)
    assert row[0] == "101" and row[3:6] == ["2 + 1", day(0), day(2)]
    assert arriving["rows"][0]["link"] == str(Reservation.objects.get(number=1).public_id)
    assert cells(departing) == cells(staying) == []
    # They have not slept here yet, so there is no breakfast for them.
    assert [row[1:] for row in cells(meals)] == [["0", "0", "0"], ["0", "0", "0"], ["2", "1", "3"]]

    _arriving, _departing, staying, meals = report(boss, "daily", hotel, start=1)
    assert len(staying["rows"]) == 1
    assert [row[3] for row in cells(meals)] == ["3", "0", "3"]

    _arriving, departing, _staying, meals = report(boss, "daily", hotel, start=2)
    assert len(departing["rows"]) == 1
    assert [row[3] for row in cells(meals)] == ["3", "0", "0"]


def test_an_inquiry_is_shown_but_gets_no_meals(boss, hotel, book):  # noqa: F811
    book(boss, {"arrival": day(0), "departure": day(1)})
    ReservedRoom.objects.update(status=Status.INQUIRY)
    Reservation.objects.update(hold_until=timezone.localdate() + timedelta(days=1))
    arriving, *_others, meals = report(boss, "daily", hotel, start=0)
    assert len(arriving["rows"]) == 1
    assert {row[3] for row in cells(meals)} == {"0"}


# --------------------------------------------------------------------------
# Occupancy
# --------------------------------------------------------------------------
def test_occupancy(boss, hotel, book, rooms):  # noqa: F811
    """Two rooms for four nights, one of them out of order for one night: 7 available."""
    book(boss)  # nights 10 and 11, 100 each
    RoomOutage.objects.create(
        room=rooms[1],
        valid_from=timezone.localdate() + timedelta(days=12),
        valid_to=timezone.localdate() + timedelta(days=12),
        reason="repair",
    )
    dropped = book(boss)
    post(boss, f"reservations/{dropped['id']}/cancel", {"reason": "x"})

    by_type, by_day = report(boss, "occupancy", hotel, start=10, end=13)
    assert by_type["total"][1:] == ["7", "2", "28.6", "200.00", "100.00", "28.57"]
    assert [row[1:4] for row in cells(by_day)] == [
        ["2", "1", "50.0"],
        ["2", "1", "50.0"],
        ["1", "0", "0.0"],
        ["2", "0", "0.0"],
    ]


# --------------------------------------------------------------------------
# Tourist tax
# --------------------------------------------------------------------------
def test_tourist_tax(boss, hotel, stay, tourist_tax):  # noqa: F811
    reserved = ReservedRoom.objects.get()
    assert report(boss, "tourist-tax", hotel)[0]["total"] == [None, "0", "0"]  # not checked in

    reserved.status = Status.CHECKED_OUT
    reserved.save()
    common = {"reserved_room": reserved, "sex": "F", "arrived_at": timezone.now() - timedelta(days=2)}
    Guest.objects.create(first_name="Мария", last_name="Иванова", citizenship="BG", **common)
    tax, groups, countries = report(boss, "tourist-tax", hotel)
    assert cells(tax) == [["0.77", "2", "1.54"]]  # only one has come, for 2 nights
    assert [row[1:] for row in cells(groups)] == [["1", "2"], ["0", "0"]]
    assert "2" in groups["note"] and "4" in groups["note"]  # was he not entered?

    Guest.objects.create(first_name="Hans", last_name="Muster", citizenship="DE", **common)
    tax, groups, countries = report(boss, "tourist-tax", hotel)
    assert cells(tax) == [["0.77", "4", "3.08"]]
    assert [row[1:] for row in cells(groups)] == [["1", "2"], ["1", "2"]]
    assert len(countries["rows"]) == 2
    # Only the nights of the period.
    assert cells(report(boss, "tourist-tax", hotel, start=-1)[0]) == [["0.77", "2", "1.54"]]


def test_nights_without_a_tax_rate_are_not_hidden(boss, hotel, stay):  # noqa: F811
    ReservedRoom.objects.update(status=Status.CHECKED_OUT)
    came = timezone.now() - timedelta(days=2)
    Guest.objects.create(reserved_room=ReservedRoom.objects.get(), citizenship="BG", arrived_at=came)
    tax = report(boss, "tourist-tax", hotel)[0]
    assert cells(tax) == [[None, "2", None]]


def test_meals_are_for_those_who_have_come(boss, hotel, stay):  # noqa: F811
    """Two nights for two; one of them came only for the second night."""
    reserved = ReservedRoom.objects.get()
    reserved.status = Status.CHECKED_OUT
    reserved.save()
    for number in (2, 1):
        came = timezone.now().replace(hour=9) - timedelta(days=number)
        Guest.objects.create(
            reserved_room=reserved, citizenship="BG", birth_date=date(1980, 1, 1), arrived_at=came
        )

    def breakfast(start):
        *_others, meals = report(boss, "daily", hotel, start=start)
        return cells(meals)[0][1:]

    assert breakfast(-1) == ["1", "0", "1"]
    assert breakfast(0) == ["2", "0", "2"]


# --------------------------------------------------------------------------
# Money
# --------------------------------------------------------------------------
def test_revenue(boss, hotel, stay, parking):  # noqa: F811
    items, sources = report(boss, "revenue", hotel)
    assert [row[1:] for row in cells(items)] == [["", "2", "200.00"], ["Alpha", "1.00", "10.00"]]
    assert items["total"][3] == "210.00"
    assert [row[1:] for row in cells(sources)] == [["1", "2", "200.00"]]
    # The night of the day before yesterday only; the parking is of yesterday.
    assert report(boss, "revenue", hotel, start=-2, end=-2)[0]["total"][3] == "100.00"


@pytest.fixture
def parking(boss, stay, hotel, alpha):  # noqa: F811
    """One parking for 10, yesterday."""
    return charge(boss, stay, sell(hotel, alpha, "Паркинг"))


def test_payments(boss, superadmin, hotel, stay):  # noqa: F811
    pay(1, "50", when=-1)
    pay(1, "20", is_refund=True)
    pay(1, "999", when=-10)
    Payment.objects.update(created_by=superadmin)
    by_method, by_employee, everything = report(boss, "payments", hotel)
    assert [row[1:] for row in cells(by_method)] == [["50.00", "20.00", "30.00"]]
    assert cells(by_employee) == [["Boss Hotel", "50.00", "20.00", "30.00"]]
    assert [row[4] for row in cells(everything)] == ["50.00", "-20.00"]
    assert everything["total"][4] == "30.00"


def test_balances(boss, hotel, stay, book):  # noqa: F811
    book(boss)  # in ten days, unpaid: not late yet
    owed, overpaid = report(boss, "balances", hotel)
    assert [row[4:] for row in cells(owed)] == [["200.00", "0", "200.00"]]
    assert overpaid["rows"] == []

    pay(1, "200")
    pay(2, "250")
    owed, overpaid = report(boss, "balances", hotel)
    assert owed["rows"] == []
    assert [(row[0], row[6]) for row in cells(overpaid)] == [("2", "50.00")]


def test_balances_agree_with_the_reservations(boss, hotel, stay, parking):  # noqa: F811
    pay(1, "30")
    owed, _overpaid = report(boss, "balances", hotel)
    (reservation,) = Reservation.objects.all()
    assert D(cells(owed)[0][6]) == reservation.balance == D("180")


def test_invoices(boss, seller, stay, invoice_book, tourist_tax):  # noqa: F811
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    by_rate, documents = report(boss, "invoices", seller)
    assert by_rate["total"][4] == documents["total"][8] == invoice["total"] == "200.00"
    assert cells(documents)[0][0] == "0000000001"
    assert sum(D(row[2]) + D(row[3]) for row in cells(by_rate)) == D("200")

    issue(boss, note(boss, invoice), invoice_book)
    by_rate, documents = report(boss, "invoices", seller)
    assert [row[8] for row in cells(documents)] == ["200.00", "-200.00"]
    assert by_rate["total"][2:] == ["0.00", "0.00", "0.00"]


def test_a_cancelled_invoice_is_listed_without_amounts(boss, seller, stay, invoice_book):  # noqa: F811
    from_stay(boss, stay, kind="proforma")
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    response = post(boss, f"invoices/{invoice['id']}/cancel", {"reason": "Грешен клиент"})
    assert response.status_code == 200, response.json()
    by_rate, documents = report(boss, "invoices", seller)
    assert by_rate["rows"] == []
    assert [(row[0], row[8]) for row in cells(documents)] == [("0000000001", "0")]


# --------------------------------------------------------------------------
# Rights and what is chosen
# --------------------------------------------------------------------------
def test_rights(make_manager, alpha, hotel, other_hotel):
    user = make_manager(companies=[alpha], properties=[hotel], codes=["reports.view"])
    client = client_for(user)
    names = [item["name"] for item in client.get(f"{API}reports/").json()]
    assert names == ["daily", "occupancy", "tourist-tax"]
    report(client, "payments", hotel, status=403)
    assert client.get(f"{API}reports/payments/excel/").status_code == 403
    assert "property" in errors_of(client, other_hotel)
    # Without the right for money there are no amounts.
    assert len(report(client, "occupancy", hotel)[0]["columns"]) == 4

    nobody = client_for(make_manager("other@example.com", properties=[hotel], codes=[]))
    assert nobody.get(f"{API}reports/").json() == []
    report(nobody, "daily", hotel, status=403)


def errors_of(client, hotel, **query):
    query = {"property": str(hotel.public_id), "date_from": day(0), "date_to": day(0), **query}
    return errors(client.get(f"{API}reports/occupancy/", query))


def test_what_is_chosen_is_checked(boss, hotel):
    assert set(errors(boss.get(f"{API}reports/occupancy/"))) == {"property", "date_from", "date_to"}
    assert "date_to" in errors_of(boss, hotel, date_to=day(-1))
    assert "date_to" in errors_of(boss, hotel, date_to=day(400))
    assert set(errors(boss.get(f"{API}reports/invoices/"))) == {"company", "date_from", "date_to"}
    missing = boss.get(f"{API}reports/nothing/")
    assert missing.status_code == 404 and code(missing) == "not_found"


def test_reports_are_in_the_language_of_the_user(boss):
    titles = {
        language: boss.get(f"{API}reports/", headers={"accept-language": language}).json()[1]["title"]
        for language in ("bg", "en")
    }
    assert titles == {"bg": "Заетост", "en": "Occupancy"}


# --------------------------------------------------------------------------
# Excel
# --------------------------------------------------------------------------
def test_excel(boss, hotel, stay, maria):  # noqa: F811
    maria.last_name = "Иванова"
    maria.first_name = "=1+1"
    maria.save()
    pay(1, "50")
    query = {"property": str(hotel.public_id), "date_from": day(-2), "date_to": day(0)}
    response = boss.get(f"{API}reports/payments/excel/", query)
    assert response.status_code == 200
    assert response["Content-Disposition"].endswith(f'payments-{day(-2)}-{day(0)}.xlsx"')
    book_ = load_workbook(BytesIO(response.content))
    assert book_.sheetnames == ["По начин на плащане", "По служител", "Всички плащания"]
    sheet = book_["Всички плащания"]
    header, row, total = list(sheet.iter_rows(min_row=4, max_row=6))
    assert header[0].value == "Дата" and header[0].font.bold
    assert (row[0].value.date(), row[4].value) == (timezone.localdate(), 50)
    # Text, not a formula.
    assert row[2].value.startswith("=1+1") and row[2].data_type == "s"
    assert total[4].value == 50
    english = boss.get(f"{API}reports/payments/excel/", {**query, "language": "en"})
    assert load_workbook(BytesIO(english.content)).sheetnames[2] == "All payments"


@pytest.mark.parametrize(
    "name",
    ["daily", "occupancy", "tourist-tax", "revenue", "payments", "balances", "invoices"],
)
def test_every_report_works_when_there_is_nothing(boss, hotel, alpha, name):
    subject = alpha if name == "invoices" else hotel
    tables = report(boss, name, subject)
    for table in tables:
        for row in [*cells(table), *([table["total"]] if table["total"] else [])]:
            assert len(row) == len(table["columns"])
    kind = "company" if name == "invoices" else "property"
    query = {kind: str(subject.public_id), "date_from": day(-2), "date_to": day(0)}
    assert boss.get(f"{API}reports/{name}/excel/", query).status_code == 200
