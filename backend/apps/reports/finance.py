"""Reports about money: turnover, payments, debts and issued invoices."""

from collections import defaultdict
from collections.abc import Callable
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.core.models import ALIVE
from apps.invoicing.models import Invoice, InvoiceLine, Kind, State
from apps.reservations.models import (
    Charge,
    ChargeKind,
    Payment,
    Reservation,
    ReservedRoom,
    Source,
    not_released,
)

from .operations import SOLD, sold_nights
from .table import LinkTo, Query, Row, Table, day, money, number, percent, text, total_of


def _totals(rows: list[Row], *columns: int) -> list[Decimal]:
    return [total_of(row.cells[index] for row in rows) for index in columns]


# --------------------------------------------------------------------------
# Turnover
# --------------------------------------------------------------------------
def revenue(query: Query) -> list[Table]:
    """By the day on which the service is given, whenever it is paid or invoiced."""
    language = get_language()
    nights = sold_nights(query)
    stayed = nights.aggregate(count=Count("id"), sum=Sum("amount"))
    rows = [Row([_("Accommodation"), "", stayed["count"], stayed["sum"] or Decimal(0)])]
    charges = Charge.objects.filter(
        reservation__property=query.hotel,
        reservation__deleted_marker=ALIVE,
        is_cancelled=False,
        day__range=(query.start, query.end),
    ).select_related("hotel_service__service", "company")
    sums: dict = defaultdict(lambda: [Decimal(0), Decimal(0)])
    for charge in charges:
        is_penalty = charge.kind == ChargeKind.PENALTY
        name = _("Penalties") if is_penalty else charge.hotel_service.service.name_in(language)
        item = sums[name, charge.company.name if charge.company else ""]
        item[0] += charge.quantity
        item[1] += charge.amount
    rows += [
        Row([name, company, quantity, amount])
        for (name, company), (quantity, amount) in sorted(sums.items(), key=lambda item: -item[1][1])
    ]

    by_source = nights.values_list("reserved_room__reservation__source").annotate(
        reservations=Count("reserved_room__reservation", distinct=True), count=Count("id"), sum=Sum("amount")
    )
    source_rows = [
        Row([str(Source(source).label), *numbers]) for source, *numbers in by_source.order_by("-sum")
    ]
    return [
        Table(
            _("What it comes from"),
            [text(_("Item")), text(_("Company")), number(_("Quantity")), money(_("Amount"))],
            rows,
            total=[_("Total"), "", None, *_totals(rows, 3)],
            note=_(
                "With VAT, by the day of the night or the service, not by the day of payment. "
                "Days ahead are included as reserved."
            ),
        ),
        Table(
            _("Nights by source of the reservation"),
            [text(_("Source")), number(_("Reservations")), number(_("Nights")), money(_("Amount"))],
            source_rows,
            total=[_("Total"), *_totals(source_rows, 1, 2, 3)],
        ),
    ]


# --------------------------------------------------------------------------
# Payments
# --------------------------------------------------------------------------
def _payment_sums(
    title: str, column: str, payments: list[Payment], name_of: Callable[[Payment], str]
) -> Table:
    sums: dict = defaultdict(lambda: [Decimal(0), Decimal(0)])
    for payment in payments:
        sums[name_of(payment)][payment.is_refund] += payment.amount
    rows = [
        Row([name, received, returned, received - returned])
        for name, (received, returned) in sorted(sums.items())
    ]
    return Table(
        title,
        [text(column), money(_("Received")), money(_("Returned")), money(_("Difference"))],
        rows,
        total=[_("Total"), *_totals(rows, 1, 2, 3)],
    )


def payments(query: Query) -> list[Table]:
    language = get_language()
    found = list(
        Payment.objects.filter(
            reservation__property=query.hotel,
            reservation__deleted_marker=ALIVE,
            paid_on__range=(query.start, query.end),
        )
        .select_related("reservation__client", "method", "created_by")
        .order_by("paid_on", "id")
    )

    def method_of(payment: Payment) -> str:
        return payment.method.name_in(language)

    def employee_of(payment: Payment) -> str:
        return payment.created_by.get_full_name() if payment.created_by else "—"

    rows = [
        Row(
            [
                payment.paid_on,
                payment.reservation.number,
                payment.reservation.client.display_name,
                method_of(payment),
                payment.signed_amount,
                employee_of(payment),
                payment.notes,
            ],
            link=str(payment.reservation.public_id),
        )
        for payment in found
    ]
    return [
        _payment_sums(_("By payment method"), _("Payment method"), found, method_of),
        _payment_sums(_("By employee"), _("Entered by"), found, employee_of),
        Table(
            _("All payments"),
            [
                day(_("Date")),
                number(_("Reservation")),
                text(_("Client")),
                text(_("Payment method")),
                money(_("Amount")),
                text(_("Entered by")),
                text(_("Notes")),
            ],
            rows,
            total=[None, None, _("Total"), "", *_totals(rows, 4), "", ""],
            link_to=LinkTo.RESERVATION,
        ),
    ]


# --------------------------------------------------------------------------
# Debts
# --------------------------------------------------------------------------
def _balances_table(title: str, column: str, rows: list[Row], note: str) -> Table:
    rows.sort(key=lambda row: (row.cells[3], row.cells[0]))
    return Table(
        title,
        [
            number(_("Reservation")),
            text(_("Payer")),
            day(_("Arrival")),
            day(_("Departure")),
            money(_("Due")),
            money(_("Paid")),
            money(column),
        ],
        rows,
        total=[None, _("Total"), None, None, *_totals(rows, 4, 5, 6)],
        note=note,
        link_to=LinkTo.RESERVATION,
    )


def balances(query: Query) -> list[Table]:
    """The sums are made in the database: a hotel has many old reservations, nearly all paid."""
    due: dict[int, Decimal] = defaultdict(Decimal)
    paid: dict[int, Decimal] = defaultdict(Decimal)

    def add(target: dict, queryset, column: str, sign: int = 1) -> None:
        ours = queryset.filter(reservation__property=query.hotel, reservation__deleted_marker=ALIVE)
        for reservation, amount in ours.order_by().values_list("reservation").annotate(sum=Sum(column)):
            target[reservation] += sign * amount

    add(due, ReservedRoom.objects.filter(not_released(), status__in=SOLD), "price")
    add(due, Charge.objects.filter(is_cancelled=False), "amount")
    add(paid, Payment.objects.filter(is_refund=False), "amount")
    add(paid, Payment.objects.filter(is_refund=True), "amount", -1)

    differ = [pk for pk in {*due, *paid} if due[pk] != paid[pk]]
    found = Reservation.objects.filter(pk__in=differ).select_related("client", "payer")
    owed, overpaid = [], []
    for reservation in found.prefetch_related("rooms"):
        balance = due[reservation.pk] - paid[reservation.pk]
        arrivals = [room.arrival for room in reservation.rooms.all() if room.status in SOLD]
        if balance > 0 and arrivals and min(arrivals) > timezone.localdate():
            continue  # still ahead: nothing is late
        row = Row(
            [
                reservation.number,
                (reservation.payer or reservation.client).display_name,
                reservation.arrival,
                reservation.departure,
                due[reservation.pk],
                paid[reservation.pk],
                abs(balance),
            ],
            link=str(reservation.public_id),
        )
        (owed if balance > 0 else overpaid).append(row)
    return [
        _balances_table(
            _("Unpaid"),
            _("Left to pay"),
            owed,
            _("Guests who have arrived or left, and cancelled reservations with a penalty."),
        ),
        _balances_table(
            _("Overpaid"),
            _("Overpaid by"),
            overpaid,
            _("Also money received for cancelled reservations and inquiries."),
        ),
    ]


# --------------------------------------------------------------------------
# Issued invoices
# --------------------------------------------------------------------------
def _sign(kind: str) -> int:
    return -1 if kind == Kind.CREDIT_NOTE else 1


def _invoice_row(invoice: Invoice) -> Row:
    is_cancelled = invoice.state == State.CANCELLED
    # "+ 0" turns "-0.00" into "0.00".
    amounts = [_sign(invoice.kind) * amount + 0 for amount in (invoice.net, invoice.vat, invoice.total)]
    cells = [
        invoice.full_number,
        invoice.issued_on,
        invoice.tax_event_on,
        invoice.get_kind_display(),
        invoice.recipient.get("name", ""),
        invoice.recipient.get("vat_number") or invoice.recipient.get("eik", ""),
        *([Decimal(0)] * 3 if is_cancelled else amounts),
        invoice.get_state_display(),
    ]
    return Row(cells, link=str(invoice.public_id))


def invoices(query: Query) -> list[Table]:
    """By the day of issue. A cancelled document is listed too, because it keeps its number."""
    found = (
        Invoice.objects.filter(company=query.company, issued_on__range=(query.start, query.end))
        .exclude(kind=Kind.PROFORMA)
        .exclude(state=State.DRAFT)
    )
    sums: dict = defaultdict(lambda: [Decimal(0)] * 3)
    lines = InvoiceLine.objects.filter(invoice__in=found.issued()).order_by()
    by_rate = lines.values_list("vat_rate", "vat_ground", "invoice__kind").annotate(
        sum_net=Sum("net"), sum_vat=Sum("vat"), sum_gross=Sum("gross")
    )
    for rate, ground, kind, *amounts in by_rate:
        before = sums[rate, ground]
        sums[rate, ground] = [old + _sign(kind) * new for old, new in zip(before, amounts, strict=True)]
    rate_rows = [
        Row([rate, ground, *values]) for (rate, ground), values in sorted(sums.items(), reverse=True)
    ]

    rows = [_invoice_row(invoice) for invoice in found.order_by("issued_on", "number")]
    amount_columns = [money(_("Taxable amount")), money(_("VAT")), money(_("Total"))]
    return [
        Table(
            _("By VAT rate"),
            [percent(_("Rate")), text(_("Ground")), *amount_columns],
            rate_rows,
            total=[None, _("Total"), *_totals(rate_rows, 2, 3, 4)],
            note=_(
                "Credit notes are subtracted. The documents are chosen by the day of issue; "
                "the accountant decides in which VAT period each one goes."
            ),
        ),
        Table(
            _("Documents"),
            [
                text(_("Number")),
                day(_("Issued on")),
                day(_("Tax event")),
                text(_("Document")),
                text(_("Client")),
                text(_("VAT number or company number")),
                *amount_columns,
                text(_("Status")),
            ],
            rows,
            total=[_("Total"), None, None, "", "", "", *_totals(rows, 6, 7, 8), ""],
            link_to=LinkTo.INVOICE,
        ),
    ]
