"""Drafts filled in from a reservation."""

from collections import Counter
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.catalog.models import Unit
from apps.core.exceptions import ConflictError
from apps.core.languages import in_every_language
from apps.core.models import SoftDeleteQuerySet
from apps.nomenclatures.models import VatCategory
from apps.organizations.models import Activity, Company, PropertyOperator
from apps.reservations.models import DROPPED, Charge, Reservation, ReservedRoom

from .calculation import to_cents
from .models import Invoice, InvoiceLine, Kind, LineKind, State, TouristTaxRate
from .services import advance_left, corrected_total, save_draft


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
def _counting(reservation: Reservation) -> list[Invoice]:
    """Drafts and issued invoices. An invoice credited in full does not count."""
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
    return invoices


def rooms_to_invoice(reservation: Reservation) -> list[ReservedRoom]:
    """Those that are in no other invoice or draft."""
    done = set(
        InvoiceLine.objects.filter(
            invoice__in=_counting(reservation), kind=LineKind.ACCOMMODATION
        ).values_list("reserved_room_id", flat=True)
    )
    rooms = reservation.rooms.exclude(status__in=DROPPED).select_related("room_type", "room")
    return [room for room in rooms.prefetch_related("nights", "guests") if room.pk not in done]


def _tourist_tax(reserved: ReservedRoom, rates: list[TouristTaxRate]) -> Counter:
    """How many person-nights there are for each amount of the tax. After the check-in: of those who came."""
    persons: Counter = Counter()
    for night in reserved.nights.all():
        rate = next((rate for rate in rates if rate.valid_from <= night.day), None)
        if rate and rate.amount:
            persons[rate.amount] += reserved.persons_on(night.day)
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
            **in_every_language(describe_tax),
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
        **in_every_language(describe_stay),
        unit=Unit.NIGHT,
        quantity=Decimal(count),
        unit_price=((reserved.price - tax) / count).quantize(Decimal("0.0001")),
        vat_category=category,
        reserved_room=reserved,
    )
    return [stay, *taxes]


# --------------------------------------------------------------------------
# Services and penalties
# --------------------------------------------------------------------------
def invoiced_charges(reservation: Reservation) -> set[int]:
    lines = InvoiceLine.objects.filter(invoice__in=_counting(reservation), charge__isnull=False)
    return set(lines.values_list("charge_id", flat=True))


def charges_to_invoice(reservation: Reservation, company: Company, with_stays: bool) -> list[Charge]:
    """Those that this company sells. Penalties go with the stays."""
    done = invoiced_charges(reservation)
    charges = reservation.charges.filter(is_cancelled=False).select_related("vat_category")
    return [
        charge
        for charge in charges
        if charge.pk not in done
        and (charge.company_id == company.pk or (charge.company_id is None and with_stays))
    ]


def _charge_line(charge: Charge) -> InvoiceLine:
    return InvoiceLine(
        kind=LineKind.OTHER,
        description=charge.description,
        translations=charge.translations,
        unit=charge.unit,
        quantity=charge.quantity,
        unit_price=charge.unit_price,
        vat_category=charge.vat_category,
        charge=charge,
    )


def runs_the_accommodation(reservation: Reservation, company: Company) -> bool:
    """Or nobody does: then the user decides."""
    today = timezone.localdate()
    operators = set(
        PropertyOperator.objects.filter(
            Q(valid_to=None) | Q(valid_to__gte=today),
            property=reservation.property_id,
            activity=Activity.ACCOMMODATION,
            valid_from__lte=today,
        ).values_list("company_id", flat=True)
    )
    return not operators or company.pk in operators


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
                **in_every_language(describe),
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
        **in_every_language(describe),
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

    with_stays = runs_the_accommodation(reservation, company)
    rooms = rooms_to_invoice(reservation) if with_stays else []
    charges = charges_to_invoice(reservation, company, with_stays)
    if not rooms and not charges:
        raise ConflictError(_("Everything in the reservation is already invoiced."), code="all_invoiced")
    days = [room.departure for room in rooms] + [charge.day for charge in charges]
    invoice.tax_event_on = min(today, max(days))
    vat_rate = Decimal(0)
    if company.vat_number:
        vat_rate = category.rate_on(invoice.tax_event_on) or Decimal(0)
    rates = list(TouristTaxRate.objects.filter(property=reservation.property_id).order_by("-valid_from"))
    lines = [line for room in rooms for line in _stay_lines(room, rates, category, vat_rate)]
    lines += [_charge_line(charge) for charge in charges]
    if kind == Kind.INVOICE:
        total = sum((to_cents(line.quantity * line.unit_price) for line in lines), Decimal(0))
        lines += _deductions(reservation, company, total)
    save_draft(invoice, lines)
    return invoice
