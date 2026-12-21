"""What a report consists of: tables with typed columns.

The screen and the Excel file are both made from it, so a new report is only a function that
returns tables (see ``registry.py``).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from django.db import models

from apps.organizations.models import Company, Property

Cell = str | int | Decimal | date | None


class ColumnType(models.TextChoices):
    TEXT = "text"
    DATE = "date"
    NUMBER = "number"
    MONEY = "money"
    PERCENT = "percent"


class LinkTo(models.TextChoices):
    """The page that a row opens."""

    RESERVATION = "reservation"
    INVOICE = "invoice"


@dataclass(frozen=True)
class Column:
    title: str
    type: str = ColumnType.TEXT


@dataclass
class Row:
    cells: Sequence[Cell]
    link: str | None = None  # public id of the record


@dataclass
class Table:
    title: str
    columns: list[Column]
    rows: list[Row] = field(default_factory=list)
    total: Sequence[Cell] | None = None
    note: str = ""
    link_to: str = ""


@dataclass(frozen=True)
class Query:
    """What the user chose. A report declares which of these it needs."""

    start: date
    end: date  # included
    hotel: Property | None = None
    company: Company | None = None
    with_money: bool = False


def text(title: str) -> Column:
    return Column(title)


def day(title: str) -> Column:
    return Column(title, ColumnType.DATE)


def number(title: str) -> Column:
    return Column(title, ColumnType.NUMBER)


def money(title: str) -> Column:
    return Column(title, ColumnType.MONEY)


def percent(title: str) -> Column:
    return Column(title, ColumnType.PERCENT)


def percent_of(part, whole) -> Decimal | None:
    return (Decimal(part) * 100 / whole).quantize(Decimal("0.1")) if whole > 0 else None


def per_unit(amount: Decimal, count: int) -> Decimal | None:
    return (amount / count).quantize(Decimal("0.01")) if count > 0 else None


def total_of(values) -> Decimal:
    return sum(values, Decimal(0))
