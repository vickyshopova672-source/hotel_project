"""Invoices and the other documents for a sale.

    Company --< Invoice >-- Client            who sells and who buys
    Invoice --< InvoiceLine                   what is sold; prices are in euro and include VAT
    Invoice --< Invoice (``corrects``)        debit and credit notes to an invoice
    Property --< TouristTaxRate               the municipal tax per person and night

A document starts as a draft, which can be changed freely and has no number. Issuing gives it the
next number of an invoice book and copies the data of both sides into it. From then on nothing in
it changes (VAT Act, art. 116): a mistake is corrected with a note, or the document is cancelled
and keeps its number.
"""

from builtins import property as computed  # ``property`` is a field of TouristTaxRate
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext as _now
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import Unit
from apps.core.exceptions import ConflictError
from apps.core.models import AliveManager, AllObjectsManager, BaseModel, SoftDeleteQuerySet, unique_alive
from apps.nomenclatures.models import PaymentMethod, VatCategory
from apps.organizations.models import Company, InvoiceBook, Property
from apps.parties.models import Client
from apps.pricing.models import PriceField
from apps.reservations.models import Charge, Reservation, ReservedRoom


class Kind(models.TextChoices):
    PROFORMA = "proforma", _("Proforma invoice")
    INVOICE = "invoice", _("Invoice")
    DEBIT_NOTE = "debit_note", _("Debit note")
    CREDIT_NOTE = "credit_note", _("Credit note")


NOTES = (Kind.DEBIT_NOTE, Kind.CREDIT_NOTE)


class State(models.TextChoices):
    DRAFT = "draft", _("Draft")
    ISSUED = "issued", _("Issued")
    CANCELLED = "cancelled", _("Cancelled (document)")


class Series(models.TextChoices):
    """A proforma is not a tax document and must not take numbers from the invoices."""

    TAX = "tax", _("Invoices and notes")
    PROFORMA = "proforma", _("Proforma invoices")


class InvoiceQuerySet(SoftDeleteQuerySet):
    def issued(self) -> "InvoiceQuerySet":
        return self.filter(state=State.ISSUED)


class AliveInvoices(AliveManager.from_queryset(InvoiceQuerySet)):
    pass


class AllInvoices(AllObjectsManager.from_queryset(InvoiceQuerySet)):
    pass


class Invoice(BaseModel):
    soft_delete_ignored_relations = ("lines",)

    kind = models.CharField(_("document"), max_length=20, choices=Kind.choices, default=Kind.INVOICE)
    state = models.CharField(
        _("state"), max_length=20, choices=State.choices, default=State.DRAFT, editable=False
    )
    company = models.ForeignKey(
        Company, models.PROTECT, verbose_name=_("company"), related_name="issued_invoices"
    )
    client = models.ForeignKey(Client, models.PROTECT, verbose_name=_("client"), related_name="invoices")
    reservation = models.ForeignKey(
        Reservation,
        models.PROTECT,
        verbose_name=_("reservation"),
        related_name="invoices",
        null=True,
        blank=True,
    )
    # Only of notes: the invoice they change, and why.
    corrects = models.ForeignKey(
        "self", models.PROTECT, verbose_name=_("to invoice"), related_name="notes", null=True, blank=True
    )
    correction_reason = models.CharField(_("reason for the note"), max_length=200, blank=True)
    # For money received before the service. It is deducted from the final invoice.
    is_advance = models.BooleanField(_("for an advance payment"), default=False)

    tax_event_on = models.DateField(_("date of the tax event"))
    payment_method = models.ForeignKey(
        PaymentMethod,
        models.PROTECT,
        verbose_name=_("payment method"),
        related_name="invoices",
        null=True,
        blank=True,
    )
    due_on = models.DateField(_("pay until"), null=True, blank=True)
    remarks = models.CharField(_("text in the document"), max_length=500, blank=True)

    net = PriceField(_("taxable amount"), default=0, editable=False)
    vat = PriceField(_("VAT"), default=0, editable=False)
    total = PriceField(_("total"), default=0, editable=False)

    # Set when it is issued.
    series = models.CharField(max_length=10, choices=Series.choices, editable=False)
    book = models.ForeignKey(
        InvoiceBook,
        models.PROTECT,
        verbose_name=_("invoice book"),
        related_name="invoices",
        null=True,
        blank=True,
        editable=False,
    )
    number = models.BigIntegerField(_("number"), null=True, blank=True, editable=False)
    issued_on = models.DateField(_("issued on"), null=True, blank=True, editable=False)
    issued_by = models.CharField(_("issued by"), max_length=310, blank=True, editable=False)
    # Copies: later changes of the company or the client do not change the document.
    supplier = models.JSONField(_("supplier"), default=dict, blank=True, editable=False)
    recipient = models.JSONField(_("recipient"), default=dict, blank=True, editable=False)

    cancelled_at = models.DateTimeField(_("cancelled at"), null=True, blank=True, editable=False)
    cancellation_reason = models.CharField(
        _("reason for the cancellation"), max_length=200, blank=True, editable=False
    )

    objects = AliveInvoices()
    all_objects = AllInvoices()

    class Meta:
        verbose_name = _("invoice")
        verbose_name_plural = _("invoices")
        ordering = ["-id"]
        constraints = [
            # Many drafts without a number are allowed: NULL is never equal to NULL.
            unique_alive("company", "series", "number", name="invoicing_number_unique_alive"),
            models.CheckConstraint(
                condition=Q(state=State.DRAFT, number__isnull=True)
                | (~Q(state=State.DRAFT) & Q(number__isnull=False, issued_on__isnull=False)),
                name="invoicing_number_when_issued",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.full_number}".strip()

    def save(self, *args, **kwargs) -> None:
        self.series = Series.PROFORMA if self.kind == Kind.PROFORMA else Series.TAX
        super().save(*args, **kwargs)

    def check_can_soft_delete(self) -> None:
        if self.state != State.DRAFT:
            raise ConflictError(
                _now("An issued document is never deleted. Cancel it or issue a note."), code="invoice_issued"
            )

    @computed
    def is_note(self) -> bool:
        return self.kind in NOTES

    @computed
    def full_number(self) -> str:
        """Ten digits, as required by art. 114."""
        return "" if self.number is None else f"{self.number:010d}"

    @computed
    def signed_total(self) -> Decimal:
        return -self.total if self.kind == Kind.CREDIT_NOTE else self.total


class LineKind(models.TextChoices):
    ACCOMMODATION = "accommodation", _("Accommodation")
    TOURIST_TAX = "tourist_tax", _("Tourist tax")
    ADVANCE = "advance", _("Deducted advance")
    OTHER = "other", _("Other")


class InvoiceLine(models.Model):
    """Not a ``BaseModel``: the lines of a draft are rewritten with it, and later they are frozen."""

    part_of = "invoice"

    invoice = models.ForeignKey(Invoice, models.CASCADE, related_name="lines")
    position = models.PositiveSmallIntegerField()
    kind = models.CharField(_("kind"), max_length=20, choices=LineKind.choices, default=LineKind.OTHER)
    description = models.CharField(_("description"), max_length=300)
    translations = models.JSONField(_("description in other languages"), default=dict, blank=True)
    unit = models.CharField(_("unit"), max_length=20, choices=Unit.choices, default=Unit.PIECE)
    quantity = models.DecimalField(
        _("quantity"),
        max_digits=10,
        decimal_places=2,
        default=1,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    # Four decimals: the price of a night is often an average. Negative for a discount or an advance.
    unit_price = models.DecimalField(_("unit price with VAT"), max_digits=12, decimal_places=4)
    vat_category = models.ForeignKey(
        VatCategory, models.PROTECT, verbose_name=_("VAT category"), related_name="invoice_lines"
    )
    # Which stay, service, penalty or advance it is for, so that nothing is invoiced twice.
    reserved_room = models.ForeignKey(
        ReservedRoom, models.PROTECT, related_name="invoice_lines", null=True, blank=True
    )
    advance_invoice = models.ForeignKey(
        Invoice, models.PROTECT, related_name="deductions", null=True, blank=True
    )
    charge = models.ForeignKey(Charge, models.PROTECT, related_name="invoice_lines", null=True, blank=True)

    vat_rate = models.DecimalField(_("VAT, %"), max_digits=5, decimal_places=2, editable=False)
    vat_ground = models.CharField(_("legal ground for no VAT"), max_length=200, blank=True, editable=False)
    net = PriceField(_("taxable amount"), editable=False)
    vat = PriceField(_("VAT"), editable=False)
    gross = PriceField(_("amount with VAT"), editable=False)

    class Meta:
        verbose_name = _("invoice line")
        verbose_name_plural = _("invoice lines")
        ordering = ["position"]

    def __str__(self) -> str:
        return self.description

    def description_in(self, language: str) -> str:
        return self.translations.get(language) or self.description

    @computed
    def unit_net(self) -> Decimal:
        """The law requires the unit price without VAT."""
        return (self.unit_price * 100 / (100 + self.vat_rate)).quantize(Decimal("0.0001"))


class TouristTaxRate(BaseModel):
    """Decided by the municipality, in force from ``valid_from`` until the next one.

    Without VAT. The prices of the rooms include it; invoices show it on a separate line.
    """

    property = models.ForeignKey(
        Property, models.PROTECT, verbose_name=_("hotel"), related_name="tourist_tax_rates"
    )
    amount = PriceField(_("per person and night"), validators=[MinValueValidator(0)])
    valid_from = models.DateField(_("from"))

    class Meta:
        verbose_name = _("tourist tax rate")
        verbose_name_plural = _("tourist tax rates")
        ordering = ["-valid_from"]
        constraints = [
            unique_alive("property", "valid_from", name="invoicing_tourist_tax_unique_alive"),
            models.CheckConstraint(condition=Q(amount__gte=0), name="invoicing_tourist_tax_amount"),
        ]

    def __str__(self) -> str:
        return str(self.amount)
