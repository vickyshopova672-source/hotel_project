from django.conf import settings
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.core.models import SoftDeleteQuerySet
from apps.invoicing.calculation import vat_totals
from apps.invoicing.models import NOTES, Invoice, InvoiceLine, Kind, State, TouristTaxRate
from apps.invoicing.services import corrected_total
from apps.nomenclatures.models import PaymentMethod, VatCategory
from apps.organizations.access import accessible_companies
from apps.organizations.api.serializers import company_field, in_scope, property_field
from apps.organizations.models import InvoiceBook
from apps.parties.models import Client
from apps.pricing.api.serializers import LocalNameField, price_field
from apps.pricing.models import CENT
from apps.reservations.models import Charge, Reservation, ReservedRoom


def invoices_of(user: User) -> SoftDeleteQuerySet:
    return Invoice.objects.filter(company__in=accessible_companies(user))


def books_of(user: User) -> SoftDeleteQuerySet:
    return InvoiceBook.objects.filter(company__in=accessible_companies(user))


class InvoiceLineSerializer(serializers.ModelSerializer):
    vat_category = PublicIdRelatedField(queryset=VatCategory.objects.all())
    vat_category_name = LocalNameField(source="vat_category")
    reserved_room = PublicIdRelatedField(
        queryset=ReservedRoom.objects.all(),
        scope=in_scope(ReservedRoom, "reservation__property"),
        allow_null=True,
        required=False,
    )
    advance_invoice = PublicIdRelatedField(
        queryset=Invoice.objects.all(), scope=invoices_of, allow_null=True, required=False
    )
    charge = PublicIdRelatedField(
        queryset=Charge.objects.all(),
        scope=in_scope(Charge, "reservation__property"),
        allow_null=True,
        required=False,
    )
    translations = serializers.DictField(
        child=serializers.CharField(max_length=300, allow_blank=True),
        required=False,
        help_text='The description in other languages: {"en": "..."}.',
    )

    class Meta:
        model = InvoiceLine
        fields = [
            "kind",
            "description",
            "translations",
            "unit",
            "quantity",
            "unit_price",
            "vat_category",
            "vat_category_name",
            "reserved_room",
            "advance_invoice",
            "charge",
            "vat_rate",
            "vat_ground",
            "net",
            "vat",
            "gross",
        ]
        read_only_fields = ["vat_rate", "vat_ground", "net", "vat", "gross"]

    def validate_translations(self, value: dict) -> dict:
        others = {code for code, _name in settings.LANGUAGES} - {settings.LANGUAGE_CODE}
        return {code: text for code, text in value.items() if code in others and text}


class VatTotalSerializer(serializers.Serializer):
    rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    ground = serializers.CharField()
    net = price_field()
    vat = price_field()


class LinkedInvoiceSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    state = serializers.ChoiceField(choices=State.choices)

    class Meta:
        model = Invoice
        fields = ["id", "kind", "state", "full_number", "issued_on", "total"]


class InvoiceListSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    state = serializers.ChoiceField(choices=State.choices, read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    recipient_name = serializers.SerializerMethodField()
    reservation_number = serializers.IntegerField(
        source="reservation.number", read_only=True, default=None, allow_null=True
    )
    signed_total = price_field(read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "kind",
            "state",
            "is_advance",
            "full_number",
            "issued_on",
            "company_name",
            "recipient_name",
            "reservation_number",
            "signed_total",
            "is_deleted",
        ]
        read_only_fields = fields

    def get_recipient_name(self, invoice: Invoice) -> str:
        """As it was when the document was issued."""
        return invoice.recipient.get("name") or invoice.client.display_name


class InvoiceSerializer(CreateOnlyFieldsMixin, InvoiceListSerializer):
    company = company_field()
    client = PublicIdRelatedField(queryset=Client.objects.all())
    reservation = PublicIdRelatedField(
        queryset=Reservation.objects.all(), scope=in_scope(Reservation), allow_null=True, required=False
    )
    payment_method = PublicIdRelatedField(
        queryset=PaymentMethod.objects.all(), allow_null=True, required=False
    )
    payment_method_name = LocalNameField(source="payment_method", default=None, allow_null=True)
    corrects = LinkedInvoiceSerializer(read_only=True, allow_null=True)
    notes = serializers.SerializerMethodField()
    lines = InvoiceLineSerializer(many=True, required=False)
    vat_totals = serializers.SerializerMethodField()
    corrected_total = serializers.SerializerMethodField(help_text="With the issued notes.")

    class Meta(InvoiceListSerializer.Meta):
        fields = [
            *InvoiceListSerializer.Meta.fields,
            "company",
            "client",
            "reservation",
            "corrects",
            "correction_reason",
            "notes",
            "tax_event_on",
            "payment_method",
            "payment_method_name",
            "due_on",
            "remarks",
            "lines",
            "net",
            "vat",
            "total",
            "vat_totals",
            "corrected_total",
            "issued_by",
            "cancelled_at",
            "cancellation_reason",
        ]
        read_only_fields = [
            "state",
            "full_number",
            "issued_on",
            "signed_total",
            "net",
            "vat",
            "total",
            "issued_by",
            "cancelled_at",
            "cancellation_reason",
            "is_deleted",
        ]
        create_only_fields = ["kind", "reservation"]

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, Invoice) and self.instance.is_note:
            # A note is from and to the same parties as its invoice.
            for name in ("company", "client", "is_advance"):
                fields[name].read_only = True
        return fields

    def validate_kind(self, value: str) -> str:
        if value in NOTES:
            raise serializers.ValidationError("Use the action note.")
        return value

    @extend_schema_field(LinkedInvoiceSerializer(many=True))
    def get_notes(self, invoice: Invoice):
        return LinkedInvoiceSerializer(invoice.notes.order_by("id"), many=True).data

    @extend_schema_field(VatTotalSerializer(many=True))
    def get_vat_totals(self, invoice: Invoice):
        return VatTotalSerializer(vat_totals(list(invoice.lines.all())), many=True).data

    @extend_schema_field(price_field())
    def get_corrected_total(self, invoice: Invoice):
        return str(corrected_total(invoice))


class FromReservationSerializer(serializers.Serializer):
    reservation = PublicIdRelatedField(queryset=Reservation.objects.all(), scope=in_scope(Reservation))
    kind = serializers.ChoiceField(choices=[Kind.PROFORMA, Kind.INVOICE], default=Kind.INVOICE)
    company = company_field(
        required=False, help_text="By default the one that runs the accommodation in the hotel."
    )
    advance_amount = price_field(
        required=False, min_value=CENT, help_text="For an advance payment instead of for the stays."
    )


class BookOptionSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")

    class Meta:
        model = InvoiceBook
        fields = ["id", "name", "next_number", "last_issued_on"]


class IssueSerializer(serializers.Serializer):
    book = PublicIdRelatedField(
        queryset=InvoiceBook.objects.all(),
        scope=books_of,
        allow_null=True,
        default=None,
        help_text="Not for a proforma.",
    )
    issued_on = serializers.DateField(required=False, help_text="Today by default.")


class NoteSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[Kind.CREDIT_NOTE, Kind.DEBIT_NOTE])
    reason = serializers.CharField(max_length=200)


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=200)


class PdfLanguageSerializer(serializers.Serializer):
    language = serializers.ChoiceField(choices=settings.LANGUAGES, default=settings.LANGUAGE_CODE)


class TouristTaxRateSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    property = property_field()

    class Meta:
        model = TouristTaxRate
        fields = ["id", "property", "amount", "valid_from", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["property"]
