"""VAT of the lines. Prices include it, so it is taken out of them and never added on top."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from apps.pricing.models import CENT

from .models import InvoiceLine, LineKind

# Their amounts are known exactly from elsewhere: the municipality or the invoice of the advance.
FIXED = (LineKind.TOURIST_TAX, LineKind.ADVANCE)


def to_cents(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, ROUND_HALF_UP)


def without_vat(gross: Decimal, rate: Decimal) -> Decimal:
    return to_cents(gross * 100 / (100 + rate))


def calculate(lines: list[InvoiceLine]) -> None:
    """Sets ``gross``, ``net`` and ``vat``.

    The VAT is rounded once per rate and not per line: the sum of the lines is exactly the VAT of
    their total. The ``FIXED`` lines are rounded alone and the others take the difference of a cent.
    """
    by_rate: dict[Decimal, list[InvoiceLine]] = defaultdict(list)
    for line in lines:
        line.gross = to_cents(line.quantity * line.unit_price)
        by_rate[line.vat_rate].append(line)
    for rate, group in by_rate.items():
        passed = given = Decimal(0)
        # ``sorted`` keeps the order of the rest.
        for line in sorted(group, key=lambda item: item.kind not in FIXED):
            passed += line.gross
            if line.kind in FIXED:
                line.net = without_vat(line.gross, rate)
            else:
                line.net = without_vat(passed, rate) - given
            given += line.net
            line.vat = line.gross - line.net


@dataclass
class VatTotal:
    rate: Decimal
    ground: str
    net: Decimal
    vat: Decimal


def vat_totals(lines: list[InvoiceLine]) -> list[VatTotal]:
    """By rate, and by legal ground where there is no VAT."""
    totals: dict[tuple, VatTotal] = {}
    for line in lines:
        total = totals.setdefault(
            (line.vat_rate, line.vat_ground), VatTotal(line.vat_rate, line.vat_ground, Decimal(0), Decimal(0))
        )
        total.net += line.net
        total.vat += line.vat
    return sorted(totals.values(), key=lambda total: -total.rate)
