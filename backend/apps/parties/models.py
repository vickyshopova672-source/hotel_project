"""Clients and suppliers, shared by all our companies.

    Client                              a person or a company that buys from us
    SupplierCategory --< Supplier       a company we buy from
    Supplier --< SupplierContact, SupplierBankAccount

Personal data (GDPR): only what is needed now is kept. The identity document, the
personal number and the sex are required only for the register of guests and belong
to the stay, not here. See ``services.anonymize_client`` for the right to be forgotten.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.core.models import BaseModel, unique_alive
from apps.nomenclatures.models import Nomenclature, country_code, currency_code
from apps.organizations.models import ContactModel


class BusinessModel(ContactModel):
    """Official numbers of a company. Two companies may share a number only in different countries."""

    # NULL and not "", because a unique index allows many NULLs.
    eik = models.CharField(_("company number"), max_length=20, null=True, blank=True)  # noqa: DJ001
    vat_number = models.CharField(_("VAT number"), max_length=20, blank=True)
    manager_name = models.CharField(_("manager"), max_length=200, blank=True)

    class Meta:
        abstract = True


# --------------------------------------------------------------------------
# Clients
# --------------------------------------------------------------------------
class ClientKind(models.TextChoices):
    PERSON = "person", _("Person")
    COMPANY = "company", _("Company")


class Client(BaseModel, BusinessModel):
    kind = models.CharField(_("kind"), max_length=10, choices=ClientKind.choices)

    first_name = models.CharField(_("first name"), max_length=100, blank=True)
    middle_name = models.CharField(_("middle name"), max_length=100, blank=True)
    last_name = models.CharField(_("last name"), max_length=100, blank=True)
    birth_date = models.DateField(_("birth date"), null=True, blank=True)
    citizenship = models.CharField(_("citizenship"), max_length=2, blank=True, validators=[country_code])

    company_name = models.CharField(_("company name"), max_length=200, blank=True)

    # For sorting and searching persons and companies together.
    display_name = models.CharField(max_length=310, editable=False, db_index=True)
    language = models.CharField(
        _("language"), max_length=10, choices=settings.LANGUAGES, default=settings.LANGUAGE_CODE
    )

    # Advertising needs a consent that we can prove: when and how it was given.
    marketing_consent = models.BooleanField(_("agrees to advertising"), default=False)
    marketing_consent_at = models.DateTimeField(_("consent given at"), null=True, blank=True, editable=False)
    marketing_consent_source = models.CharField(_("how the consent was given"), max_length=200, blank=True)

    is_active = models.BooleanField(_("active"), default=True)
    notes = models.TextField(_("notes"), blank=True)
    anonymized_at = models.DateTimeField(_("anonymized at"), null=True, blank=True, editable=False)

    class Meta:
        verbose_name = _("client")
        verbose_name_plural = _("clients")
        ordering = ["display_name"]
        constraints = [
            unique_alive("country", "eik", name="parties_client_eik_unique_alive"),
            models.CheckConstraint(
                condition=Q(anonymized_at__isnull=False)
                | (Q(kind=ClientKind.PERSON) & ~Q(first_name="") & ~Q(last_name=""))
                | (Q(kind=ClientKind.COMPANY) & ~Q(company_name="")),
                name="parties_client_has_name",
            ),
        ]

    def __str__(self) -> str:
        return self.display_name or str(_("Anonymized client"))

    def save(self, *args, **kwargs) -> None:
        names = [self.first_name, self.middle_name, self.last_name]
        self.display_name = self.company_name or " ".join(filter(None, names))
        super().save(*args, **kwargs)

    @property
    def is_anonymized(self) -> bool:
        return self.anonymized_at is not None


# --------------------------------------------------------------------------
# Suppliers
# --------------------------------------------------------------------------
class SupplierCategory(Nomenclature):
    class Meta:
        verbose_name = _("supplier category")
        verbose_name_plural = _("supplier categories")
        ordering = ["name"]
        constraints = [unique_alive("name", name="parties_supplier_category_name_unique_alive")]


class Supplier(BaseModel, BusinessModel):
    # Parts of the supplier.
    soft_delete_ignored_relations = ("contacts", "bank_accounts")

    name = models.CharField(_("name"), max_length=200)
    category = models.ForeignKey(
        SupplierCategory,
        models.PROTECT,
        verbose_name=_("category"),
        related_name="suppliers",
        null=True,
        blank=True,
    )
    payment_term_days = models.PositiveSmallIntegerField(
        _("payment term, days"), null=True, blank=True, validators=[MaxValueValidator(365)]
    )
    is_active = models.BooleanField(_("active"), default=True)
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        verbose_name = _("supplier")
        verbose_name_plural = _("suppliers")
        ordering = ["name"]
        constraints = [unique_alive("country", "eik", name="parties_supplier_eik_unique_alive")]

    def __str__(self) -> str:
        return self.name


class SupplierContact(BaseModel):
    supplier = models.ForeignKey(Supplier, models.PROTECT, related_name="contacts")
    name = models.CharField(_("name"), max_length=200)
    position = models.CharField(_("position"), max_length=100, blank=True)
    phone = models.CharField(_("phone"), max_length=50, blank=True)
    email = models.EmailField(_("email"), blank=True)

    class Meta:
        verbose_name = _("contact person")
        verbose_name_plural = _("contact persons")
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class SupplierBankAccount(BaseModel):
    supplier = models.ForeignKey(Supplier, models.PROTECT, related_name="bank_accounts")
    bank_name = models.CharField(_("bank"), max_length=100)
    iban = models.CharField("IBAN", max_length=34)
    bic = models.CharField("BIC", max_length=11, blank=True)
    currency = models.CharField(_("currency"), max_length=3, default="EUR", validators=[currency_code])

    class Meta:
        verbose_name = _("supplier bank account")
        verbose_name_plural = _("supplier bank accounts")
        ordering = ["bank_name"]
        constraints = [unique_alive("supplier", "iban", name="parties_supplier_iban_unique_alive")]

    def __str__(self) -> str:
        return f"{self.bank_name} {self.iban}"
