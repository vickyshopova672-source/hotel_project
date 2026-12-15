"""Drafts filled in from a reservation."""

from collections import Counter
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language, override
from django.utils.translation import gettext as _

from apps.catalog.models import Unit
from apps.core.exceptions import ConflictError
from apps.core.models import SoftDeleteQuerySet
from apps.nomenclatures.models import VatCategory
from apps.organizations.models import Activity, Company, PropertyOperator
from apps.reservations.models import DROPPED, Reservation, ReservedRoom

from .calculation import to_cents
from .models import Invoice, InvoiceLine, Kind, LineKind, State, TouristTaxRate
from .services import advance_left, corrected_total, save_draft


def _texts(describe: Callable[[], str]) -> dict:
    """The text in the main language and in the others, for printing."""
    texts = {}
    for language, _name in settings.LANGUAGES:
        with override(language):
            texts[language] = describe()
    return {"description": texts.pop(settings.LANGUAGE_CODE), "translations": texts}


def _day(value: date) -> str:
    return date_format(value, "d.m.Y")  # the same in every language: 01/02 can be read in two ways


def accommodation_category() -> VatCategory:
    category = VatCategory.objects.filter(is_accommodation=True).first()
    if category is None:
        raise ConflictError(
            _("Choose which VAT category is for the nights: Nomenclatures, VAT."), code="no_accommodation_vat"
        )
    return category


def default_company(reservation: Reservation, allowed: SoftDeleteQuerySet) -> Company:
    """The one that runs the accommodation in the hotel now."""
    today = timezone.localdate()
    operator = PropertyOperator.objects.filter(
        Q(valid_to=None) | Q(valid_to__gte=today),
        property=reservation.property_id,
        activity=Activity.ACCOMMODATION,
        valid_from__lte=today,
    ).first()
    company = operator and allowed.alive().filter(pk=operator.company_id, is_active=True).first()
    if not company:
        raise ValidationError(
            {"company": _("Choose the company: no company of yours runs the accommodation in the hotel.")}
        )
    return company


# --------------------------------------------------------------------------
# Stays
# --------------------------------------------------------------------------
def rooms_to_invoice(reservation: Reservation) -> list[ReservedRoom]:
    """Those that are in no other invoice or draft. An invoice credited in full does not count."""
    invoices = [
        invoice
        for invoice in Invoice.objects.filter(reservation=reservation, kind=Kind.INVOICE)
        if invoice.state == State.DRAFT or (invoice.state == State.ISSUED and corrected_total(invoice) > 0)
    ]
    # An invoice whose advance covered everything is for 0 but is valid.
    invoices += [
        invoice
        for invoice in Invoice.objects.issued().filter(reservation=reservation, kind=Kind.INVOICE, total=0)
    ]
    done = set(
        InvoiceLine.objects.filter(invoice__in=invoices, kind=LineKind.ACCOMMODATION).values_list(
            "reserved_room_id", flat=True
        )
    )
    rooms = reservation.rooms.exclude(status__in=DROPPED).select_related("room_type", "room")
    return [room for room in rooms.prefetch_related("nights") if room.pk not in done]


def _tourist_tax(reserved: ReservedRoom, rates: list[TouristTaxRate]) -> Counter:
    """How many person-nights there are for each amount of the tax."""
    persons: Counter = Counter()
    for night in reserved.nights.all():
        rate = next((rate for rate in rates if rate.valid_from <= night.day), None)
        if rate and rate.amount:
            persons[rate.amount] += reserved.expected_guests
    return persons


def _stay_lines(reserved: ReservedRoom, rates: list, category: VatCategory, vat_rate: Decimal) -> list:
    """The nights and the tourist tax, which together are exactly the agreed price."""

    def describe_stay() -> str:
        room = reserved.room_type.name_in(get_language())
        if reserved.room:
            room = f"{room}, {_('room')} {reserved.room.number}"
        return f"{_('Accommodation')}: {room}, {_day(reserved.arrival)} – {_day(reserved.departure)}"

    def describe_tax() -> str:
        return f"{_('Tourist tax')}, {_day(reserved.arrival)} – {_day(reserved.departure)}"

    taxes = [
        InvoiceLine(
            kind=LineKind.TOURIST_TAX,
            **_texts(describe_tax),
            unit=Unit.PERSON_NIGHT,
            quantity=Decimal(persons),
            unit_price=(amount * (100 + vat_rate) / 100).quantize(Decimal("0.0001")),
            vat_category=category,
            reserved_room=reserved,
        )
        for amount, persons in sorted(_tourist_tax(reserved, rates).items())
    ]
    tax = sum((to_cents(line.quantity * line.unit_price) for line in taxes), Decimal(0))
    if tax > reserved.price:  # a free stay: the hotel pays the tax itself
        taxes, tax = [], Decimal(0)
    count = len(reserved.nights.all())
    stay = InvoiceLine(
        kind=LineKind.ACCOMMODATION,
        **_texts(describe_stay),
        unit=Unit.NIGHT,
        quantity=Decimal(count),
        unit_price=((reserved.price - tax) / count).quantize(Decimal("0.0001")),
        vat_category=category,
        reserved_room=reserved,
    )
    return [stay, *taxes]


# --------------------------------------------------------------------------
# Advances
# --------------------------------------------------------------------------
def _advances(reservation: Reservation, company: Company) -> list[Invoice]:
    found = Invoice.objects.issued().filter(
        reservation=reservation, company=company, kind=Kind.INVOICE, is_advance=True
    )
    return list(found.order_by("number"))


def _deductions(reservation: Reservation, company: Company, upto: Decimal) -> list[InvoiceLine]:
    lines = []
    for advance in _advances(reservation, company):
        amount = min(advance_left(advance), upto)
        if amount <= 0:
            continue

        def describe(advance=advance) -> str:
            return _("Deducted advance, invoice %(number)s of %(day)s") % {
                "number": advance.full_number,
                "day": _day(advance.issued_on),
            }

        lines.append(
            InvoiceLine(
                kind=LineKind.ADVANCE,
                **_texts(describe),
                quantity=Decimal(1),
                unit_price=-amount,
                vat_category=advance.lines.first().vat_category,
                advance_invoice=advance,
            )
        )
        upto -= amount
    return lines


def _advance_line(reservation: Reservation, amount: Decimal, category: VatCategory) -> InvoiceLine:
    def describe() -> str:
        return _("Advance payment for accommodation, reservation %(number)s") % {"number": reservation.number}

    return InvoiceLine(
        kind=LineKind.OTHER,
        **_texts(describe),
        quantity=Decimal(1),
        unit_price=amount,
        vat_category=category,
    )


@transaction.atomic
def draft_from_reservation(
    reservation: Reservation, *, kind: str, company: Company, advance_amount: Decimal | None = None
) -> Invoice:
    """``advance_amount`` makes a document for an advance instead of one for the stays."""
    Reservation.objects.select_for_update().get(pk=reservation.pk)  # two people, the same rooms
    today = timezone.localdate()
    category = accommodation_category()
    invoice = Invoice(
        kind=kind,
        company=company,
        client=reservation.payer or reservation.client,
        reservation=reservation,
        is_advance=advance_amount is not None,
        tax_event_on=today,
    )
    if advance_amount is not None:
        last_paid = reservation.payments.filter(is_refund=False).order_by("-paid_on").first()
        if last_paid and kind == Kind.INVOICE:
            invoice.tax_event_on = last_paid.paid_on
            invoice.payment_method = last_paid.method if last_paid.method.is_active else None
        save_draft(invoice, [_advance_line(reservation, advance_amount, category)])
        return invoice

    rooms = rooms_to_invoice(reservation)
    if not rooms:
        raise ConflictError(_("All rooms of the reservation are already in an invoice."), code="all_invoiced")
    invoice.tax_event_on = min(today, max(room.departure for room in rooms))
    vat_rate = Decimal(0)
    if company.vat_number:
        vat_rate = category.rate_on(invoice.tax_event_on) or Decimal(0)
    rates = list(TouristTaxRate.objects.filter(property=reservation.property_id).order_by("-valid_from"))
    lines = [line for room in rooms for line in _stay_lines(room, rates, category, vat_rate)]
    if kind == Kind.INVOICE:
        total = sum((to_cents(line.quantity * line.unit_price) for line in lines), Decimal(0))
        lines += _deductions(reservation, company, total)
    save_draft(invoice, lines)
    return invoice
