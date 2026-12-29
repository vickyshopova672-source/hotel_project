"""Business rules for companies and hotels.

``save_*`` take an instance with the new values already set (new or existing)
and validate it before saving. Rules that compare several rows first lock the
parent row, so that two simultaneous requests cannot both pass the check.
"""

from collections.abc import Callable
from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.core.exceptions import ConflictError, ProtectedError
from apps.core.services import ensure_unique, restore, save_record, soft_delete
from apps.nomenclatures.models import Country, Currency, require_listed

from .access import require_full_access
from .models import (
    MAX_INVOICE_NUMBER,
    BankAccount,
    Building,
    Company,
    InvoiceBook,
    Outlet,
    Property,
    PropertyOperator,
    UserAccess,
)
from .validators import compact, is_valid_bic, is_valid_eik, is_valid_iban, is_valid_vat_number


def _lock(instance) -> None:
    type(instance).all_objects.select_for_update().get(pk=instance.pk)


# --------------------------------------------------------------------------
# Companies
# --------------------------------------------------------------------------
@transaction.atomic
def check_company_numbers(record) -> None:
    """Normalizes and checks ``eik`` and ``vat_number`` of our company, a client or a supplier."""
    record.eik = compact(record.eik)
    record.vat_number = compact(record.vat_number)
    if record.country == "BG" and record.eik and not is_valid_eik(record.eik):
        raise ValidationError({"eik": _("Invalid company number (EIK).")})
    if record.vat_number and not is_valid_vat_number(record.vat_number):
        raise ValidationError({"vat_number": _("Invalid VAT number. Example: BG123456789.")})


def check_account_numbers(account) -> None:
    """Normalizes and checks the numbers of a bank account, ours or of a supplier."""
    account.iban = compact(account.iban)
    account.bic = compact(account.bic)
    if not is_valid_iban(account.iban):
        raise ValidationError({"iban": _("Invalid IBAN.")})
    if account.bic and not is_valid_bic(account.bic):
        raise ValidationError({"bic": _("Invalid BIC.")})
    require_listed(Currency, account, "currency")


def save_company(company: Company, *, actor: User) -> None:
    if company.pk is None:
        require_full_access(actor)
    require_listed(Country, company, "country")
    check_company_numbers(company)
    ensure_unique(Company, "eik", company.eik, exclude_pk=company.pk)
    save_record(company)


@transaction.atomic
def delete_company(company: Company) -> None:
    employees = UserAccess.objects.filter(employer=company, user__in=User.objects.all()).count()
    if employees:
        raise ProtectedError(
            _("The company has employees and cannot be deleted."),
            code="company_has_employees",
            details={"users": employees},
        )
    soft_delete(company)


# --------------------------------------------------------------------------
# Bank accounts: exactly one default per company
# --------------------------------------------------------------------------
def _other_defaults(account: BankAccount):
    return BankAccount.objects.filter(company=account.company_id, is_default=True).exclude(pk=account.pk)


@transaction.atomic
def save_bank_account(account: BankAccount) -> None:
    _lock(account.company)
    check_account_numbers(account)
    ensure_unique(BankAccount, "iban", account.iban, exclude_pk=account.pk)

    if not _other_defaults(account).exists():
        account.is_default = True  # the first one, or the only default being unticked
    elif account.is_default:
        for other in _other_defaults(account):
            other.is_default = False
            other.save()
    save_record(account)


@transaction.atomic
def restore_bank_account(account: BankAccount) -> None:
    _lock(account.company)
    restore(account)
    if account.is_default and _other_defaults(account).exists():
        account.is_default = False
        account.save()


# --------------------------------------------------------------------------
# Invoice books
# --------------------------------------------------------------------------
def format_invoice_number(number: int) -> str:
    return f"{number:010d}"


def _check_book_overlap(book: InvoiceBook) -> None:
    other = (
        InvoiceBook.objects.filter(
            company=book.company_id,
            start_number__lte=book.end_number,
            end_number__gte=book.start_number,
        )
        .exclude(pk=book.pk)
        .first()
    )
    if other:
        raise ValidationError(
            {
                "start_number": _("The numbers overlap with the book “%(name)s” (%(start)s – %(end)s).")
                % {
                    "name": other.name,
                    "start": format_invoice_number(other.start_number),
                    "end": format_invoice_number(other.end_number),
                }
            }
        )


def _check_numbers_unchanged(book: InvoiceBook) -> None:
    """After the first document only the program moves the next number: no gaps and no repetition."""
    previous = InvoiceBook.objects.filter(pk=book.pk).first()
    if previous is None or previous.last_issued_on is None:
        return
    for field in ("start_number", "next_number"):
        if getattr(book, field) != getattr(previous, field):
            raise ValidationError({field: _("Documents have been issued from this book.")})


@transaction.atomic
def take_invoice_number(book: InvoiceBook, issued_on: date) -> int:
    """The next number of the book. Called only together with the document that takes it."""
    _lock(book)
    book = InvoiceBook.objects.get(pk=book.pk)
    if not book.is_active:
        raise ConflictError(_("The invoice book is not active."), code="book_not_active")
    if book.next_number > book.end_number:
        raise ConflictError(_("The invoice book is used up. Choose another one."), code="book_used_up")
    if book.last_issued_on and issued_on < book.last_issued_on:
        raise ValidationError(
            {
                "issued_on": _("There already is a document of %(day)s in this book.")
                % {"day": date_format(book.last_issued_on, "SHORT_DATE_FORMAT")}
            }
        )
    number = book.next_number
    book.next_number += 1
    book.last_issued_on = issued_on
    save_record(book)
    return number


@transaction.atomic
def save_invoice_book(book: InvoiceBook) -> None:
    _lock(book.company)
    if book.pk:
        _lock(book)  # a number may be taken at the moment
    _check_numbers_unchanged(book)
    if book.next_number is None:
        book.next_number = book.start_number
    if not 1 <= book.start_number <= MAX_INVOICE_NUMBER:
        raise ValidationError({"start_number": _("Invoice numbers have up to 10 digits.")})
    if not book.start_number <= book.end_number <= MAX_INVOICE_NUMBER:
        raise ValidationError(
            {"end_number": _("The last number must be at least the first one, with up to 10 digits.")}
        )
    if not book.start_number <= book.next_number <= book.end_number + 1:
        raise ValidationError({"next_number": _("The next number must be within the book.")})
    ensure_unique(InvoiceBook, "name", book.name, exclude_pk=book.pk, company=book.company_id)
    _check_book_overlap(book)
    save_record(book)


@transaction.atomic
def delete_invoice_book(book: InvoiceBook) -> None:
    """A used book must stay: otherwise its numbers could be given to a new one."""
    _lock(book)
    book.refresh_from_db()
    if book.next_number > book.start_number:
        raise ProtectedError(
            _("Numbers from this book have been used. Deactivate it instead of deleting it."),
            code="invoice_book_used",
        )
    soft_delete(book)


@transaction.atomic
def restore_invoice_book(book: InvoiceBook) -> None:
    _lock(book.company)
    _check_book_overlap(book)
    restore(book)


# --------------------------------------------------------------------------
# Hotels
# --------------------------------------------------------------------------
# Other modules that prepare something for a new hotel.
_created_listeners: list[Callable[[Property], None]] = []


def on_property_created(listener: Callable[[Property], None]) -> None:
    _created_listeners.append(listener)


@transaction.atomic
def save_property(hotel: Property, *, actor: User) -> None:
    is_new = hotel.pk is None
    if is_new:
        require_full_access(actor)
    require_listed(Country, hotel, "country")
    ensure_unique(Property, "name", hotel.name, exclude_pk=hotel.pk)
    save_record(hotel)
    if is_new:
        for listener in _created_listeners:
            listener(hotel)


def _check_operator_overlap(operator: PropertyOperator) -> None:
    clash = PropertyOperator.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=operator.valid_from),
        property=operator.property_id,
        activity=operator.activity,
    ).exclude(pk=operator.pk)
    if operator.valid_to:
        clash = clash.filter(valid_from__lte=operator.valid_to)
    other = clash.select_related("company").first()
    if other:
        raise ValidationError(
            {
                "valid_from": _("In this period the activity is already run by %(company)s.")
                % {"company": other.company.name}
            }
        )


@transaction.atomic
def save_operator(operator: PropertyOperator) -> None:
    _lock(operator.property)
    if operator.valid_to and operator.valid_to < operator.valid_from:
        raise ValidationError({"valid_to": _("The end date is before the start date.")})
    _check_operator_overlap(operator)
    save_record(operator)


@transaction.atomic
def delete_operator(operator: PropertyOperator) -> None:
    _lock(operator.property)
    runs_something_else = (
        PropertyOperator.objects.filter(property=operator.property_id, company=operator.company_id)
        .exclude(pk=operator.pk)
        .exists()
    )
    outlets = Outlet.objects.filter(property=operator.property_id, company=operator.company_id).count()
    if outlets and not runs_something_else:
        raise ProtectedError(
            _("The company has outlets in this hotel. Change or delete them first."),
            code="operator_has_outlets",
            details={"outlets": outlets},
        )
    soft_delete(operator)


@transaction.atomic
def restore_operator(operator: PropertyOperator) -> None:
    _lock(operator.property)
    _check_operator_overlap(operator)
    restore(operator)


def save_building(building: Building) -> None:
    ensure_unique(Building, "name", building.name, exclude_pk=building.pk, property=building.property_id)
    save_record(building)


@transaction.atomic
def save_outlet(outlet: Outlet) -> None:
    _lock(outlet.property)
    operates_here = PropertyOperator.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=timezone.localdate()),
        property=outlet.property_id,
        company=outlet.company_id,
    ).exists()
    if not operates_here:
        raise ValidationError({"company": _("This company does not run any activity in the hotel.")})
    ensure_unique(Outlet, "name", outlet.name, exclude_pk=outlet.pk, property=outlet.property_id)
    save_record(outlet)
