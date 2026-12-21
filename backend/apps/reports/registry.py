"""All reports. To add one: write a function that returns tables and list it here."""

from collections.abc import Callable
from dataclasses import dataclass

from django.db import models
from django.utils.translation import gettext_lazy as _

from . import finance, operations
from .table import Query, Table


class PeriodKind(models.TextChoices):
    """What dates the report needs."""

    DAY = "day"
    RANGE = "range"
    NONE = "none"  # as of now


class Subject(models.TextChoices):
    HOTEL = "hotel"
    COMPANY = "company"


@dataclass(frozen=True)
class Report:
    name: str
    title: str
    description: str
    build: Callable[[Query], list[Table]]
    period: str = PeriodKind.RANGE
    subject: str = Subject.HOTEL
    permission: str = "reports.view"


REPORTS = {
    report.name: report
    for report in (
        Report(
            "daily",
            _("The day"),
            _("Who arrives, who leaves, who stays, and how many meals to prepare."),
            operations.daily,
            period=PeriodKind.DAY,
        ),
        Report(
            "occupancy",
            _("Occupancy"),
            _("How many of the rooms are sold, by room type and by day."),
            operations.occupancy,
        ),
        Report(
            "tourist-tax",
            _("Tourist tax and guests"),
            _("Person-nights and tax for the municipality; guests by country."),
            operations.tourist_tax,
        ),
        Report(
            "revenue",
            _("Turnover"),
            _("Nights, services and penalties, and where the reservations come from."),
            finance.revenue,
            permission="reports.finance",
        ),
        Report(
            "payments",
            _("Payments"),
            _("Received and returned money, by payment method and by employee."),
            finance.payments,
            permission="reports.finance",
        ),
        Report(
            "balances",
            _("Unpaid and overpaid"),
            _("Reservations with something left to pay or to return, as of now."),
            finance.balances,
            period=PeriodKind.NONE,
            permission="reports.finance",
        ),
        Report(
            "invoices",
            _("Issued invoices"),
            _("Invoices and notes of a company, with the VAT by rates, for the accountant."),
            finance.invoices,
            subject=Subject.COMPANY,
            permission="reports.finance",
        ),
    )
}
