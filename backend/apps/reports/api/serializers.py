from datetime import date
from decimal import Decimal

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.organizations.api.serializers import company_field, property_field
from apps.reports.registry import PeriodKind, Subject
from apps.reports.table import ColumnType, LinkTo, Query

MAX_DAYS = 366


class CellField(serializers.CharField):
    """A date as 2027-07-05 and a number with a decimal point; the type of the column says which."""

    def to_representation(self, value):
        if isinstance(value, date):
            return value.isoformat()
        return f"{value:f}" if isinstance(value, Decimal) else str(value)


class CellsField(serializers.ListField):
    child = CellField(allow_null=True)


class ReportColumnSerializer(serializers.Serializer):
    title = serializers.CharField()
    type = serializers.ChoiceField(choices=ColumnType.choices)


class ReportRowSerializer(serializers.Serializer):
    link = serializers.UUIDField(allow_null=True, help_text="Id of the record; see ``link_to`` of the table.")
    cells = CellsField()


class ReportTableSerializer(serializers.Serializer):
    title = serializers.CharField()
    note = serializers.CharField()
    link_to = serializers.ChoiceField(choices=LinkTo.choices, allow_blank=True)
    columns = ReportColumnSerializer(many=True)
    rows = ReportRowSerializer(many=True)
    total = CellsField(allow_null=True)


class ReportSerializer(serializers.Serializer):
    """A report that the user may open."""

    name = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField()
    period = serializers.ChoiceField(choices=PeriodKind.choices)
    subject = serializers.ChoiceField(choices=Subject.choices)


class ReportQuerySerializer(serializers.Serializer):
    """Which of these are required depends on ``period`` and ``subject`` of the report."""

    property = property_field(required=False)
    company = company_field(required=False)
    date_from = serializers.DateField(required=False, help_text="Or the day.")
    date_to = serializers.DateField(required=False, help_text="Included.")
    language = serializers.ChoiceField(
        choices=settings.LANGUAGES, required=False, help_text="Of the Excel file: a link sends no header."
    )

    def validate(self, attrs):
        report = self.context["report"]
        required = {"property" if report.subject == Subject.HOTEL else "company"}
        if report.period != PeriodKind.NONE:
            required.add("date_from")
        if report.period == PeriodKind.RANGE:
            required.add("date_to")
        missing = [name for name in required if name not in attrs]
        if missing:
            raise serializers.ValidationError(dict.fromkeys(missing, _("This field is required.")))
        if report.period == PeriodKind.RANGE:
            days = (attrs["date_to"] - attrs["date_from"]).days
            if days < 0:
                raise serializers.ValidationError({"date_to": _("The end is before the start.")})
            if days >= MAX_DAYS:
                raise serializers.ValidationError({"date_to": _("Choose a period of up to one year.")})
        return attrs

    def to_query(self, *, with_money: bool) -> Query:
        report, values = self.context["report"], self.validated_data
        start = values["date_from"] if report.period != PeriodKind.NONE else timezone.localdate()
        return Query(
            start=start,
            end=values["date_to"] if report.period == PeriodKind.RANGE else start,
            hotel=values.get("property"),
            company=values.get("company"),
            with_money=with_money,
        )
