"""API for invoices, limited to the companies of the user, and for the tourist tax of the hotels."""

from django.db import transaction
from django.http import HttpResponse
from django_filters import rest_framework as filters
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.viewsets import BaseModelViewSet
from apps.invoicing import from_reservation, services
from apps.invoicing.models import Invoice, InvoiceLine, Kind, State, TouristTaxRate
from apps.invoicing.pdf import invoice_pdf
from apps.organizations.access import accessible_companies, accessible_properties

from .serializers import (
    BookOptionSerializer,
    CancelSerializer,
    FromReservationSerializer,
    InvoiceListSerializer,
    InvoiceSerializer,
    IssueSerializer,
    NoteSerializer,
    PdfLanguageSerializer,
    TouristTaxRateSerializer,
)


class InvoiceFilter(filters.FilterSet):
    kind = filters.ChoiceFilter(choices=Kind.choices)
    state = filters.ChoiceFilter(choices=State.choices)
    company = filters.UUIDFilter(field_name="company__public_id")
    reservation = filters.UUIDFilter(field_name="reservation__public_id")
    client = filters.UUIDFilter(field_name="client__public_id")
    issued_from = filters.DateFilter(field_name="issued_on", lookup_expr="gte")
    issued_to = filters.DateFilter(field_name="issued_on", lookup_expr="lte")


class InvoiceViewSet(BaseModelViewSet):
    queryset = Invoice.all_objects.select_related(
        "company", "client", "reservation", "payment_method", "corrects"
    ).prefetch_related("lines__vat_category", "lines__reserved_room", "lines__advance_invoice")
    serializer_class = InvoiceSerializer
    permission_module = "invoices"
    action_permissions = {"issue": "invoices.issue", "cancel": "invoices.cancel", "books": "invoices.issue"}
    filterset_class = InvoiceFilter
    search_fields = ["number", "client__display_name", "client__eik", "reservation__number"]
    ordering_fields = ["number", "issued_on", "client__display_name", "company__name", "total"]
    ordering = ["-id"]

    def scope_queryset(self, queryset):
        return queryset.filter(company__in=accessible_companies(self.request.user))

    def get_serializer_class(self):
        return InvoiceListSerializer if self.action == "list" else InvoiceSerializer

    def _save(self, serializer, invoice: Invoice) -> None:
        values = dict(serializer.validated_data)
        lines = values.pop("lines", None)
        for name, value in values.items():
            setattr(invoice, name, value)
        services.save_draft(invoice, None if lines is None else [InvoiceLine(**line) for line in lines])
        serializer.instance = self.get_queryset().get(pk=invoice.pk)

    @transaction.atomic
    def perform_create(self, serializer) -> None:
        self._save(serializer, Invoice())

    @transaction.atomic
    def perform_update(self, serializer) -> None:
        self._save(serializer, services.lock_draft(serializer.instance))

    def _validated(self, serializer_class, data) -> dict:
        serializer = serializer_class(data=data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def _answer(self, invoice: Invoice, code: int = status.HTTP_200_OK) -> Response:
        return Response(self.get_serializer(self.get_queryset().get(pk=invoice.pk)).data, status=code)

    @extend_schema(request=FromReservationSerializer, responses={201: InvoiceSerializer})
    @action(detail=False, methods=["post"], url_path="from-reservation")
    def from_reservation(self, request, *args, **kwargs):
        """A draft with the stays that are not invoiced yet, or for an advance payment."""
        data = self._validated(FromReservationSerializer, request.data)
        company = data.get("company") or from_reservation.default_company(
            data["reservation"], accessible_companies(request.user)
        )
        invoice = from_reservation.draft_from_reservation(
            data["reservation"], kind=data["kind"], company=company, advance_amount=data.get("advance_amount")
        )
        return self._answer(invoice, status.HTTP_201_CREATED)

    @extend_schema(responses={200: BookOptionSerializer(many=True)}, filters=False)
    @action(detail=True, methods=["get"], pagination_class=None, filter_backends=[])
    def books(self, request, *args, **kwargs):
        """The invoice books from which this document can be issued."""
        return Response(BookOptionSerializer(services.books_for(self.get_object()), many=True).data)

    @extend_schema(request=IssueSerializer, responses={200: InvoiceSerializer})
    @action(detail=True, methods=["post"])
    def issue(self, request, *args, **kwargs):
        invoice = self.get_object()
        services.issue(
            invoice, actor=request.user, request=request, **self._validated(IssueSerializer, request.data)
        )
        return self._answer(invoice)

    @extend_schema(request=CancelSerializer, responses={200: InvoiceSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, *args, **kwargs):
        invoice = self.get_object()
        services.cancel(invoice, request=request, **self._validated(CancelSerializer, request.data))
        return self._answer(invoice)

    @extend_schema(request=NoteSerializer, responses={201: InvoiceSerializer})
    @action(detail=True, methods=["post"])
    def note(self, request, *args, **kwargs):
        """A draft of a credit or debit note to this invoice."""
        note = services.make_note(self.get_object(), **self._validated(NoteSerializer, request.data))
        return self._answer(note, status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={201: InvoiceSerializer})
    @action(detail=True, methods=["post"], url_path="to-invoice")
    def to_invoice(self, request, *args, **kwargs):
        """A draft invoice with the contents of this proforma."""
        return self._answer(services.make_invoice(self.get_object()), status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[PdfLanguageSerializer], responses={(200, "application/pdf"): OpenApiTypes.BINARY}
    )
    @action(detail=True, methods=["get"])
    def pdf(self, request, *args, **kwargs):
        invoice = self.get_object()
        language = self._validated(PdfLanguageSerializer, request.query_params)["language"]
        response = HttpResponse(invoice_pdf(invoice, language), content_type="application/pdf")
        name = f"{invoice.kind}-{invoice.full_number or 'draft'}-{language}.pdf"
        response["Content-Disposition"] = f'inline; filename="{name}"'
        response["Cache-Control"] = "private, no-store"
        return response


class TouristTaxRateFilter(filters.FilterSet):
    property = filters.UUIDFilter(field_name="property__public_id")


class TouristTaxRateViewSet(BaseModelViewSet):
    queryset = TouristTaxRate.all_objects.select_related("property")
    serializer_class = TouristTaxRateSerializer
    permission_module = "properties"
    filterset_class = TouristTaxRateFilter
    search_fields = ["amount"]
    ordering_fields = ["amount", "valid_from"]
    ordering = ["-valid_from", "id"]

    def scope_queryset(self, queryset):
        return queryset.filter(property__in=accessible_properties(self.request.user))

    def save_record(self, instance) -> None:
        services.save_tourist_tax_rate(instance)
