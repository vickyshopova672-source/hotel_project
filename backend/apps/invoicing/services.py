"""Business rules for invoices: drafts, issuing, notes and cancellation.

VAT Act: art. 113 (when), 114 (contents), 115 (notes), 116 (no corrections in issued documents).
"""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Max, Q
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.exceptions import ConflictError
from apps.core.models import SoftDeleteQuerySet
from apps.core.services import save_record
from apps.organizations.models import BankAccount, Company, InvoiceBook
from apps.organizations.services import take_invoice_number
from apps.parties.models import Client, ClientKind

from .calculation import calculate
from .models import NOTES, Invoice, InvoiceLine, Kind, LineKind, Series, State, TouristTaxRate

# Written in the documents, so it stays in Bulgarian in every language of the program.
NOT_REGISTERED = "чл. 113, ал. 9 от ЗДДС"


def _lock(invoice: Invoice, state: str, message: str) -> Invoice:
    locked = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if locked.state != state:
        raise ConflictError(message, code="wrong_state")
    return locked


def lock_draft(invoice: Invoice) -> Invoice:
    return _lock(invoice, State.DRAFT, _("The document has been issued and cannot be changed."))


# --------------------------------------------------------------------------
# Drafts
# --------------------------------------------------------------------------
def _check_active(invoice: Invoice, previous: Invoice | None) -> None:
    """An unchanged one is accepted: deactivating it must not block the existing drafts."""
    for field, message in (
        ("company", _("The company is not active.")),
        ("client", _("This client is not active.")),
        ("payment_method", _("This payment method is not active.")),
    ):
        record = getattr(invoice, field)
        if record is None or (previous and getattr(previous, f"{field}_id") == record.pk):
            continue
        if not record.is_active or getattr(record, "is_anonymized", False):
            raise ValidationError({field: message})


def is_vat_registered(invoice: Invoice) -> bool:
    """A note follows its invoice, even if the company has been registered in the meantime."""
    if invoice.corrects:
        return bool(invoice.corrects.supplier.get("vat_number"))
    return bool(invoice.company.vat_number)


def _set_vat(invoice: Invoice, line: InvoiceLine) -> None:
    line.vat_rate, line.vat_ground = Decimal(0), NOT_REGISTERED
    if not is_vat_registered(invoice):
        return
    if line.advance_invoice:  # deducted with the rate with which it was invoiced
        source = line.advance_invoice.lines.first()
        line.vat_rate, line.vat_ground = source.vat_rate, source.vat_ground
        return
    day = (invoice.corrects or invoice).tax_event_on
    rate = line.vat_category.rate_on(day)
    if rate is None:
        raise ValidationError(
            {
                "lines": _("“%(category)s” has no VAT rate on %(day)s.")
                % {"category": line.vat_category.name, "day": date_format(day, "SHORT_DATE_FORMAT")}
            }
        )
    line.vat_rate = rate
    line.vat_ground = "" if rate else line.vat_category.legal_ground


def _check_line(invoice: Invoice, line: InvoiceLine) -> None:
    advance = line.advance_invoice
    if (line.kind == LineKind.ADVANCE) != (advance is not None):
        raise ValidationError({"lines": _("A deducted advance needs the invoice of the advance.")})
    if advance:
        fits = (
            advance.kind == Kind.INVOICE
            and advance.is_advance
            and advance.state == State.ISSUED
            and advance.company_id == invoice.company_id
            and advance.reservation_id == invoice.reservation_id
        )
        if not fits or line.unit_price >= 0:
            raise ValidationError({"lines": _("This advance cannot be deducted here.")})
    if line.reserved_room and line.reserved_room.reservation_id != invoice.reservation_id:
        raise ValidationError({"lines": _("The room is from another reservation.")})
    charge = line.charge
    if charge and (charge.reservation_id != invoice.reservation_id or charge.is_cancelled):
        raise ValidationError({"lines": _("The service is from another reservation or is cancelled.")})


@transaction.atomic
def save_draft(invoice: Invoice, lines: list[InvoiceLine] | None = None) -> None:
    """``lines`` replace the present ones; None keeps them, with VAT for the new date or company."""
    previous = lock_draft(invoice) if invoice.pk else None
    _check_active(invoice, previous)
    if invoice.kind in NOTES and invoice.corrects is None:
        raise ValidationError({"kind": _("A note is made from the invoice it corrects.")})
    if invoice.is_note and not invoice.correction_reason.strip():
        raise ValidationError({"correction_reason": _("Enter the reason for the note.")})
    if invoice.due_on and invoice.due_on < invoice.tax_event_on:
        raise ValidationError({"due_on": _("The date is before the date of the tax event.")})
    if lines is None:
        lines = list(invoice.lines.all()) if invoice.pk else []
    for position, line in enumerate(lines, start=1):
        line.position = position
        _check_line(invoice, line)
        _set_vat(invoice, line)
    calculate(lines)
    invoice.net = sum((line.net for line in lines), Decimal(0))
    invoice.vat = sum((line.vat for line in lines), Decimal(0))
    invoice.total = invoice.net + invoice.vat
    save_record(invoice)
    InvoiceLine.objects.filter(invoice=invoice).delete()
    for line in lines:
        line.pk, line.invoice = None, invoice
    InvoiceLine.objects.bulk_create(lines)


# --------------------------------------------------------------------------
# What the issued documents add up to
# --------------------------------------------------------------------------
def corrected_total(invoice: Invoice) -> Decimal:
    """The amount of an issued invoice together with its issued notes."""
    notes = Invoice.objects.issued().filter(corrects=invoice)
    return invoice.total + sum((note.signed_total for note in notes), Decimal(0))


def advance_left(advance: Invoice) -> Decimal:
    """What has not been returned or deducted yet. A credit note gives back what it repeats."""
    left = corrected_total(advance)
    lines = InvoiceLine.objects.filter(advance_invoice=advance, invoice__in=Invoice.objects.issued())
    for line in lines.select_related("invoice"):
        if line.invoice.kind == Kind.PROFORMA:
            continue
        left += -line.gross if line.invoice.kind == Kind.CREDIT_NOTE else line.gross
    return left


# --------------------------------------------------------------------------
# Issuing
# --------------------------------------------------------------------------
def _address(record: Company | Client) -> dict:
    return {
        "country": record.country,
        "city": record.city,
        "postal_code": record.postal_code,
        "address": record.address,
    }


def describe_supplier(company: Company) -> dict:
    account = BankAccount.objects.filter(company=company, is_default=True).first()
    bank = {"bank_name": account.bank_name, "iban": account.iban, "bic": account.bic} if account else {}
    return {
        "name": company.name,
        "name_latin": company.name_latin,
        "eik": company.eik,
        "vat_number": company.vat_number,
        "manager_name": company.manager_name,
        **_address(company),
        **bank,
    }


def describe_recipient(client: Client) -> dict:
    return {
        "name": client.display_name,
        "eik": client.eik or "",
        "vat_number": client.vat_number,
        "manager_name": client.manager_name,
        **_address(client),
    }


def _check_parties(invoice: Invoice) -> None:
    supplier, recipient = invoice.company, invoice.client
    if not (supplier.address and supplier.city):
        raise ConflictError(_("Enter the address of the company first."), code="company_incomplete")
    if recipient.is_anonymized:
        raise ConflictError(_("This client is not active."), code="client_not_active")
    if not (recipient.address and recipient.city):
        raise ConflictError(
            _("The invoice needs the address and the city of the client. Enter them first."),
            code="client_incomplete",
        )
    if recipient.kind == ClientKind.COMPANY and not (recipient.eik or recipient.vat_number):
        raise ConflictError(_("Enter the company number of the client first."), code="client_incomplete")


def _check_contents(invoice: Invoice, lines: list[InvoiceLine]) -> None:
    if not lines:
        raise ConflictError(_("Add at least one line."), code="no_lines")
    if invoice.total < 0 or (invoice.is_note and invoice.total == 0):
        raise ConflictError(
            _("The amount must be positive. To return money, issue a credit note."), code="wrong_total"
        )
    if any(line.vat_rate == 0 and not line.vat_ground for line in lines):
        raise ConflictError(
            _("A line without VAT needs a legal ground. Enter it in the VAT category."), code="no_vat_ground"
        )


def _check_advances(lines: list[InvoiceLine]) -> None:
    advances = {line.advance_invoice_id for line in lines if line.advance_invoice_id}
    for advance in Invoice.objects.select_for_update().filter(pk__in=sorted(advances)).order_by("pk"):
        deducted = -sum(line.gross for line in lines if line.advance_invoice_id == advance.pk)
        if advance.state != State.ISSUED or deducted > advance_left(advance):
            raise ConflictError(
                _("From the advance in invoice %(number)s less is left than is deducted here.")
                % {"number": advance.full_number},
                code="advance_used",
            )


def _check_note(invoice: Invoice) -> None:
    original = _lock(invoice.corrects, State.ISSUED, _("The invoice has been cancelled."))
    if invoice.kind != Kind.CREDIT_NOTE:
        return
    if invoice.total > corrected_total(original) or (
        original.is_advance and invoice.total > advance_left(original)
    ):
        raise ConflictError(
            _("The credit note is for more than is left of the invoice."), code="credit_too_big"
        )


def _check_dates(invoice: Invoice, issued_on: date) -> None:
    if issued_on > timezone.localdate():
        raise ValidationError({"issued_on": _("The date is in the future.")})
    if invoice.kind != Kind.PROFORMA and invoice.tax_event_on > issued_on:
        raise ValidationError(
            {
                "issued_on": _(
                    "The tax event is later. For money received in advance issue an advance invoice."
                )
            }
        )


def _proforma_number(invoice: Invoice) -> int:
    Company.all_objects.select_for_update().get(pk=invoice.company_id)
    last = Invoice.all_objects.filter(company=invoice.company_id, series=Series.PROFORMA)
    return (last.aggregate(last=Max("number"))["last"] or 0) + 1


def _check_book(invoice: Invoice, book: InvoiceBook | None) -> None:
    if book is None:
        raise ValidationError({"book": _("Choose an invoice book.")})
    if book.company_id != invoice.company_id:
        raise ValidationError({"book": _("The invoice book belongs to another company.")})
    hotel = invoice.reservation and invoice.reservation.property_id
    if book.property_id and hotel and book.property_id != hotel:
        raise ValidationError({"book": _("The invoice book is for another hotel.")})


def books_for(invoice: Invoice) -> SoftDeleteQuerySet:
    """From which the document can be issued; those of its hotel are first."""
    books = InvoiceBook.objects.filter(
        company=invoice.company_id, is_active=True, next_number__lte=F("end_number")
    )
    if invoice.reservation:
        books = books.filter(Q(property=None) | Q(property=invoice.reservation.property_id))
    return books.order_by(F("property").desc(nulls_last=True), "start_number")


@transaction.atomic
def issue(
    invoice: Invoice,
    *,
    actor: User,
    issued_on: date | None = None,
    book: InvoiceBook | None = None,
    request=None,
) -> None:
    """Everything is checked before the number is taken, and a failure gives the number back."""
    invoice = lock_draft(invoice)
    issued_on = issued_on or timezone.localdate()
    _check_dates(invoice, issued_on)
    save_draft(invoice)  # the rates may have changed since the draft was made
    lines = list(invoice.lines.select_related("advance_invoice"))
    _check_contents(invoice, lines)
    _check_parties(invoice)
    if invoice.is_note:
        _check_note(invoice)
    if invoice.kind == Kind.PROFORMA:
        invoice.number = _proforma_number(invoice)
    else:
        _check_advances(lines)
        _check_book(invoice, book)
        invoice.number = take_invoice_number(book, issued_on)
        invoice.book = book
    invoice.state = State.ISSUED
    invoice.issued_on = issued_on
    invoice.issued_by = actor.get_full_name() or actor.email
    invoice.supplier = describe_supplier(invoice.company)
    invoice.recipient = describe_recipient(invoice.client)
    save_record(invoice)
    _record(AuditEventType.INVOICE_ISSUED, invoice, request)


def _record(event: AuditEventType, invoice: Invoice, request, **data) -> None:
    record_event(
        event,
        request=request,
        target=invoice,
        data={
            "document": invoice.kind,
            "number": invoice.full_number,
            "company": invoice.company.name,
            "total": str(invoice.total),
            **data,
        },
    )


# --------------------------------------------------------------------------
# After issuing
# --------------------------------------------------------------------------
@transaction.atomic
def cancel(invoice: Invoice, *, reason: str, request=None) -> None:
    """For a document issued by mistake. The number stays taken."""
    invoice = _lock(invoice, State.ISSUED, _("Only an issued document can be cancelled."))
    if not reason.strip():
        raise ValidationError({"reason": _("Enter the reason for the cancellation.")})
    if invoice.notes.exclude(state=State.CANCELLED).exists():
        raise ConflictError(_("There are notes to this invoice. Cancel them first."), code="has_notes")
    if invoice.deductions.filter(invoice__in=Invoice.objects.exclude(state=State.CANCELLED)).exists():
        raise ConflictError(
            _("The advance has been deducted from another invoice. Cancel that one first."),
            code="advance_used",
        )
    if invoice.kind == Kind.DEBIT_NOTE and corrected_total(invoice.corrects) < invoice.total:
        raise ConflictError(_("The amount of this note has already been credited."), code="note_credited")
    invoice.state = State.CANCELLED
    invoice.cancelled_at = timezone.now()
    invoice.cancellation_reason = reason
    save_record(invoice)
    _record(AuditEventType.INVOICE_CANCELLED, invoice, request, reason=reason)


def copy_lines(invoice: Invoice) -> list[InvoiceLine]:
    """With the links to the stays and the advances, so that they count as returned."""
    copied = (
        "kind",
        "description",
        "translations",
        "unit",
        "quantity",
        "unit_price",
        "vat_category",
        "reserved_room",
        "advance_invoice",
        "charge",
    )
    lines = invoice.lines.select_related("vat_category", "reserved_room", "advance_invoice", "charge")
    return [InvoiceLine(**{name: getattr(line, name) for name in copied}) for line in lines]


@transaction.atomic
def make_note(original: Invoice, *, kind: str, reason: str) -> Invoice:
    """A draft. A credit note starts with all lines of the invoice: what stays sold is removed."""
    original = _lock(original, State.ISSUED, _("Only an issued invoice can be corrected with a note."))
    if original.kind != Kind.INVOICE:
        raise ConflictError(_("Notes are made only to invoices."), code="not_an_invoice")
    note = Invoice(
        kind=kind,
        corrects=original,
        correction_reason=reason,
        company=original.company,
        client=original.client,
        reservation=original.reservation,
        tax_event_on=timezone.localdate(),
        payment_method=original.payment_method,
    )
    save_draft(note, copy_lines(original) if kind == Kind.CREDIT_NOTE else [])
    return note


@transaction.atomic
def make_invoice(proforma: Invoice) -> Invoice:
    """A draft with the contents of a proforma."""
    if proforma.kind != Kind.PROFORMA or proforma.state != State.ISSUED:
        raise ConflictError(_("Only an issued proforma can become an invoice."), code="not_a_proforma")
    invoice = Invoice(
        kind=Kind.INVOICE,
        company=proforma.company,
        client=proforma.client,
        reservation=proforma.reservation,
        is_advance=proforma.is_advance,
        tax_event_on=timezone.localdate(),
        payment_method=proforma.payment_method,
        remarks=proforma.remarks,
    )
    save_draft(invoice, copy_lines(proforma))
    return invoice


# --------------------------------------------------------------------------
# Tourist tax
# --------------------------------------------------------------------------
def save_tourist_tax_rate(rate: TouristTaxRate) -> None:
    taken = TouristTaxRate.objects.filter(property=rate.property_id, valid_from=rate.valid_from)
    if taken.exclude(pk=rate.pk).exists():
        raise ValidationError({"valid_from": _("There is already a rate from this date.")})
    save_record(rate)
