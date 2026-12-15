"""Lists shared by all companies and hotels.

    Country, Currency                   standard codes (ISO)
    VatCategory --< VatRate             what is taxed, and the rate from a given date
    PaymentMethod, MealPlan, AgeGroup, IdentityDocumentType
    AmenityCategory --< Amenity

``name`` is in the main language (Bulgarian). Names in other languages are in
``translations``: ``{"en": "Breakfast"}``. A new language needs no change of the tables.
"""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.exceptions import ProtectedError
from apps.core.models import BaseModel, unique_alive

NAME_LENGTH = 100
MAX_AGE = 120

country_code = RegexValidator(r"^[A-Z]{2}$", _("Enter a two-letter country code, e.g. BG."))
alpha3_code = RegexValidator(r"^[A-Z]{3}$", _("Enter a three-letter country code, e.g. BGR."))
currency_code = RegexValidator(r"^[A-Z]{3}$", _("Enter a three-letter currency code, e.g. EUR."))


class Nomenclature(BaseModel):
    name = models.CharField(_("name"), max_length=NAME_LENGTH)
    translations = models.JSONField(_("name in other languages"), default=dict, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    # The names in all languages: searching inside JSON differs between databases.
    search_text = models.CharField(max_length=1000, editable=False, default="")

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return self.name

    def name_in(self, language: str) -> str:
        return self.translations.get(language) or self.name

    def save(self, *args, **kwargs) -> None:
        self.search_text = " ".join([self.name, *self.translations.values()])[:1000]
        super().save(*args, **kwargs)


class StandardCode(Nomenclature):
    """Other records store the code itself, so it never disappears: it is only deactivated."""

    class Meta:
        abstract = True

    def check_can_soft_delete(self) -> None:
        raise ProtectedError(
            _("Standard codes cannot be deleted. Deactivate the record instead."), code="deactivate_instead"
        )


class Country(StandardCode):
    code = models.CharField(_("code"), max_length=2, validators=[country_code])
    # Used in passports and by the authorities' registers.
    alpha3 = models.CharField(_("three-letter code"), max_length=3, validators=[alpha3_code])

    class Meta:
        verbose_name = _("country")
        verbose_name_plural = _("countries")
        ordering = ["name"]
        constraints = [
            unique_alive("code", name="nom_country_code_unique_alive"),
            unique_alive("alpha3", name="nom_country_alpha3_unique_alive"),
            unique_alive("name", name="nom_country_name_unique_alive"),
        ]


class Currency(StandardCode):
    code = models.CharField(_("code"), max_length=3, validators=[currency_code])
    symbol = models.CharField(_("symbol"), max_length=5, blank=True)

    class Meta:
        verbose_name = _("currency")
        verbose_name_plural = _("currencies")
        ordering = ["code"]
        constraints = [
            unique_alive("code", name="nom_currency_code_unique_alive"),
            unique_alive("name", name="nom_currency_name_unique_alive"),
        ]


# --------------------------------------------------------------------------
# VAT
# --------------------------------------------------------------------------
class VatCategory(Nomenclature):
    """What is taxed ("Accommodation"). Services refer to it, never to a percentage,
    so a change in the law is one new ``VatRate`` and nothing else."""

    # The rates are part of the category.
    soft_delete_ignored_relations = ("rates",)

    legal_ground = models.CharField(_("legal ground for no VAT"), max_length=200, blank=True)
    # The nights in invoices. One category at most; see ``services.save_vat_category``.
    is_accommodation = models.BooleanField(_("for the nights"), default=False)
    # Penalties for cancellations and no-shows. One category at most, as above.
    is_penalty = models.BooleanField(_("for penalties"), default=False)

    class Meta:
        verbose_name = _("VAT category")
        verbose_name_plural = _("VAT categories")
        ordering = ["name"]
        constraints = [unique_alive("name", name="nom_vat_category_name_unique_alive")]

    def rate_on(self, day: date) -> Decimal | None:
        """The rate in force on ``day``; None if there is none yet.

        Chosen in Python: there are few rates and lists prefetch them.
        """
        past = [rate for rate in self.rates.all() if rate.valid_from <= day]
        return max(past, key=lambda rate: rate.valid_from).rate if past else None

    @property
    def current_rate(self) -> Decimal | None:
        return self.rate_on(timezone.localdate())


class VatRate(BaseModel):
    """In force from ``valid_from`` until the next rate of the category."""

    category = models.ForeignKey(VatCategory, models.PROTECT, related_name="rates")
    rate = models.DecimalField(
        _("rate, %"),
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    valid_from = models.DateField(_("from"))

    class Meta:
        verbose_name = _("VAT rate")
        verbose_name_plural = _("VAT rates")
        ordering = ["-valid_from"]
        constraints = [
            unique_alive("category", "valid_from", name="nom_vat_rate_from_unique_alive"),
            models.CheckConstraint(condition=Q(rate__gte=0, rate__lte=100), name="nom_vat_rate_percent"),
        ]

    def __str__(self) -> str:
        return f"{self.rate}%"


# --------------------------------------------------------------------------
# Payments and stays
# --------------------------------------------------------------------------
class PaymentKind(models.TextChoices):
    CASH = "cash", _("Cash")
    CARD = "card", _("Card")
    BANK_TRANSFER = "bank_transfer", _("Bank transfer")
    ONLINE = "online", _("Online")
    VOUCHER = "voucher", _("Voucher")
    OTHER = "other", _("Other")


class PaymentMethod(Nomenclature):
    # The program decides by the kind; the name is free text ("Card - terminal 2").
    kind = models.CharField(_("kind"), max_length=20, choices=PaymentKind.choices)

    class Meta:
        verbose_name = _("payment method")
        verbose_name_plural = _("payment methods")
        ordering = ["name"]
        constraints = [unique_alive("name", name="nom_payment_method_name_unique_alive")]


class IdentityDocumentType(Nomenclature):
    """Documents with which guests register: identity card, passport, ..."""

    class Meta:
        verbose_name = _("identity document")
        verbose_name_plural = _("identity documents")
        ordering = ["name"]
        constraints = [unique_alive("name", name="nom_identity_document_name_unique_alive")]


class MealPlan(Nomenclature):
    code = models.CharField(_("code"), max_length=5)
    breakfast = models.BooleanField(_("breakfast"), default=False)
    lunch = models.BooleanField(_("lunch"), default=False)
    dinner = models.BooleanField(_("dinner"), default=False)

    class Meta:
        verbose_name = _("meal plan")
        verbose_name_plural = _("meal plans")
        ordering = ["name"]
        constraints = [
            unique_alive("code", name="nom_meal_plan_code_unique_alive"),
            unique_alive("name", name="nom_meal_plan_name_unique_alive"),
        ]


class AgeGroup(Nomenclature):
    """Ages in completed years, both ends included; no ``to_age`` means "and older"."""

    from_age = models.PositiveSmallIntegerField(_("from age"), validators=[MaxValueValidator(MAX_AGE)])
    to_age = models.PositiveSmallIntegerField(
        _("to age"), null=True, blank=True, validators=[MaxValueValidator(MAX_AGE)]
    )

    class Meta:
        verbose_name = _("age group")
        verbose_name_plural = _("age groups")
        ordering = ["from_age"]
        constraints = [
            unique_alive("name", name="nom_age_group_name_unique_alive"),
            models.CheckConstraint(
                condition=Q(to_age__isnull=True) | Q(to_age__gte=F("from_age")), name="nom_age_group_range"
            ),
        ]

    def includes(self, age: int) -> bool:
        return self.from_age <= age and (self.to_age is None or age <= self.to_age)


# --------------------------------------------------------------------------
# Amenities
# --------------------------------------------------------------------------
class AmenityCategory(Nomenclature):
    class Meta:
        verbose_name = _("amenity category")
        verbose_name_plural = _("amenity categories")
        ordering = ["name"]
        constraints = [unique_alive("name", name="nom_amenity_category_name_unique_alive")]


class Amenity(Nomenclature):
    category = models.ForeignKey(AmenityCategory, models.PROTECT, related_name="amenities")

    class Meta:
        verbose_name = _("amenity")
        verbose_name_plural = _("amenities")
        ordering = ["category__name", "name"]
        constraints = [unique_alive("name", name="nom_amenity_name_unique_alive")]


def require_listed(model: type[StandardCode], instance: models.Model, field: str) -> None:
    """``instance.<field>`` must be the code of an active country or currency.

    A value that has not changed is accepted: deactivating a country must not
    block the records that already use it.
    """
    code = getattr(instance, field)
    if instance.pk and type(instance)._default_manager.filter(pk=instance.pk, **{field: code}).exists():
        return
    if not model.objects.filter(code=code, is_active=True).exists():
        raise ValidationError({field: _("This code is not among the active ones in the nomenclature.")})
