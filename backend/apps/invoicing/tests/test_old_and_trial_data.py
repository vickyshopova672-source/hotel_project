"""Personal data after its term, and clearing the trial data before the real work."""

from datetime import timedelta

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.core.dates import years_before
from apps.invoicing.models import Invoice
from apps.nomenclatures.models import PaymentMethod
from apps.organizations.models import InvoiceBook, Property
from apps.parties.models import Client
from apps.reservations.models import Guest, Payment, Reservation, ReservedRoom, Status
from apps.reservations.tests.conftest import book, double, maria, plan, rooms  # noqa: F401
from apps.reservations.tests.helpers import day, post
from apps.rooms.models import Room

from .test_invoicing import buyer, from_stay, invoice_book, issue, note, seller, stay  # noqa: F401

pytestmark = pytest.mark.django_db

LONG_AGO = timedelta(days=6 * 366)


def run(capsys, name, *args):
    call_command(name, *args)
    return capsys.readouterr().out


def add_guest(reserved, client=None, **extra):
    return Guest.objects.create(
        reserved_room=reserved,
        client=client,
        first_name="Мария",
        last_name="Иванова",
        birth_date="1980-12-05",
        sex="F",
        citizenship="BG",
        personal_number="8012050018",
        personal_number_index="x",
        document_type="ICA",
        document_number="641234567",
        document_number_index="y",
        **extra,
    )


def make_old():
    """Everything so far happened six years ago."""
    for model in (Client, Reservation, Invoice):
        for record in model.all_objects.all():
            old = {"created_at": record.created_at - LONG_AGO, "updated_at": record.updated_at - LONG_AGO}
            model.all_objects.filter(pk=record.pk).update(**old)
    for room in ReservedRoom.all_objects.all():
        dates = {"arrival": room.arrival - LONG_AGO, "departure": room.departure - LONG_AGO}
        ReservedRoom.all_objects.filter(pk=room.pk).update(**dates, status=Status.CHECKED_OUT)


@pytest.fixture
def terms(settings):
    settings.GUEST_RETENTION_YEARS = settings.CLIENT_RETENTION_YEARS = 5


def test_years_before():
    leap = timezone.datetime(2028, 2, 29).date()
    assert str(years_before(leap, 1)) == "2027-02-28"
    assert str(years_before(leap, 4)) == "2024-02-29"


def test_nothing_is_touched_without_terms(boss, book, capsys):  # noqa: F811
    book(boss)
    add_guest(ReservedRoom.objects.get())
    make_old()
    run(capsys, "anonymize_old_data", "--apply")
    assert Guest.objects.get().last_name == "Иванова"
    assert not Client.objects.get().is_anonymized


def test_old_guests_and_clients_are_anonymized_only_with_apply(boss, book, maria, terms, capsys):  # noqa: F811
    book(boss, notes="Алергия към ядки")
    add_guest(ReservedRoom.objects.get(), maria, arrived_at=timezone.now() - LONG_AGO)
    make_old()

    assert "1 would be anonymized" in run(capsys, "anonymize_old_data")
    assert Guest.objects.get().last_name == "Иванова"

    run(capsys, "anonymize_old_data", "--apply")
    guest = Guest.objects.get()
    assert (guest.personal_number, guest.document_number, guest.birth_date) == ("", "", None)
    assert guest.citizenship == "BG" and guest.arrived_at
    maria.refresh_from_db()
    assert maria.is_anonymized
    stored = [Guest.all_objects, Guest.history, Client.all_objects, Client.history, Reservation.history]
    everything = "".join(str(list(manager.values())) for manager in stored)
    for secret in ("Мария", "Иванова", "Алергия", "m@example.com"):
        assert secret not in everything, secret
    assert AuditEvent.objects.get(event_type="guests.anonymized").data["count"] == 1
    assert post(boss, "guests/find", {"query": "--"}).status_code in (200, 400)

    run(capsys, "anonymize_old_data", "--apply")  # nothing is left for the next day
    assert AuditEvent.objects.filter(event_type="guests.anonymized").count() == 1


def test_recent_guests_stay(boss, book, terms, capsys):  # noqa: F811
    book(boss)
    add_guest(ReservedRoom.objects.get())
    run(capsys, "anonymize_old_data", "--apply")
    assert Guest.objects.get().last_name == "Иванова"


@pytest.mark.parametrize("newer", ["reservation", "payer", "guest", "document", "change", "consent"])
def test_a_client_with_something_newer_stays(boss, stay, invoice_book, buyer, terms, capsys, newer):  # noqa: F811
    draft = from_stay(boss, stay) if newer == "document" else None
    make_old()
    other = Client.objects.create(kind="company", company_name="Агенция")
    reservation = Reservation.objects.get()
    if newer == "document":
        issue(boss, draft, invoice_book)
    elif newer == "change":
        Client.objects.get(pk=buyer.pk).save()
    elif newer == "consent":
        Client.objects.filter(pk=buyer.pk).update(marketing_consent_at=timezone.now())
    else:
        ReservedRoom.objects.update(departure=timezone.localdate())
        if newer == "payer":
            Reservation.objects.filter(pk=reservation.pk).update(client=other, payer=buyer)
        elif newer == "guest":
            Reservation.objects.filter(pk=reservation.pk).update(client=other)
            add_guest(ReservedRoom.objects.get(), buyer)

    run(capsys, "anonymize_old_data", "--apply")
    assert not Client.objects.get(pk=buyer.pk).is_anonymized


def test_a_client_with_an_unfinished_reservation_is_left(boss, book, maria, terms, capsys):  # noqa: F811
    book(boss)
    make_old()
    ReservedRoom.objects.update(status=Status.CONFIRMED)
    assert "unfinished reservation or invoice: 1" in run(capsys, "anonymize_old_data", "--apply")
    maria.refresh_from_db()
    assert not maria.is_anonymized


# --------------------------------------------------------------------------
# Trial data
# --------------------------------------------------------------------------
@pytest.fixture
def trial(boss, stay, invoice_book):  # noqa: F811
    InvoiceBook.objects.update(next_number=41)  # continues the numbers of an older program
    invoice = issue(boss, from_stay(boss, stay), invoice_book)
    issue(boss, note(boss, invoice), invoice_book)
    reserved = ReservedRoom.objects.get()
    add_guest(reserved)
    Payment.objects.create(
        reservation=reserved.reservation, paid_on=day(0), amount=10, method=PaymentMethod.objects.first()
    )


def test_trial_data_is_deleted_only_with_the_name_of_the_database(trial, capsys):
    before = Invoice.all_objects.count()
    assert "Nothing was deleted" in run(capsys, "clear_trial_data")
    with pytest.raises(CommandError):
        call_command("clear_trial_data", "--database", "another")
    assert Invoice.all_objects.count() == before == 2


def test_clearing_the_trial_data(boss, trial, book, maria, invoice_book, capsys):  # noqa: F811
    run(capsys, "clear_trial_data", "--database", str(connection.settings_dict["NAME"]))

    for model in (Invoice, Reservation, ReservedRoom, Guest, Payment, Client):
        assert not model.all_objects.exists(), model
        assert not model.history.exists(), model
    assert Property.objects.exists() and Room.objects.exists() and InvoiceBook.objects.exists()
    invoice_book.refresh_from_db()
    assert (invoice_book.next_number, invoice_book.last_issued_on) == (41, None)
    assert AuditEvent.objects.filter(event_type="system.trial_data_cleared").count() == 1

    # The work starts from the beginning.
    created = post(boss, "clients", {"kind": "person", "first_name": "Иван", "last_name": "Петров"})
    maria.pk, maria.public_id = None, created.json()["id"]  # who the fixture books for
    assert book(boss)["number"] == 1


def test_clients_can_be_kept(trial, capsys):
    run(capsys, "clear_trial_data", "--keep-clients", "--database", str(connection.settings_dict["NAME"]))
    assert Client.objects.exists() and not Reservation.all_objects.exists()
