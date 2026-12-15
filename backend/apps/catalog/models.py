"""Services sold besides the accommodation.

    ServiceCategory --< Service                 shared by all companies and hotels
    Service --< HotelService >-- Outlet         where it is sold; the seller is the company of the outlet
    HotelService --< ServicePrice               by period and, if needed, by age group

Prices are in euro and include VAT. The rate comes from the VAT category of the service.
"""

from datetime import date
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import BaseModel, unique_alive
from apps.nomenclatures.models import AgeGroup, Nomenclature, VatCategory
from apps.organizations.models import Outlet


class ServiceCategory(Nomenclature):
    class Meta:
        verbose_name = _("service category")
        verbose_name_plural = _("service categories")
        ordering = ["name"]
        constraints = [unique_alive("name", name="catalog_category_name_unique_alive")]


class Unit(models.TextChoices):
    """What one price is for."""

    PIECE = "piece", _("Piece")
    PERSON = "person", _("Person")
    HOUR = "hour", _("Hour")
    DAY = "day", _("Day")
    NIGHT = "night", _("Night")
    PERSON_NIGHT = "person_night", _("Person per night")


class Service(Nomenclature):
    category = models.ForeignKey(
        ServiceCategory, models.PROTECT, verbose_name=_("category"), related_name="services"
    )
    unit = models.CharField(_("unit"), max_length=20, choices=Unit.choices, default=Unit.PIECE)
    vat_category = models.ForeignKey(
        VatCategory, models.PROTECT, verbose_name=_("VAT category"), related_name="services"
    )
    description = models.TextField(_("description"), blank=True)

    class Meta:
        verbose_name = _("service")
        verbose_name_plural = _("services")
        ordering = ["category__name", "name"]
        constraints = [unique_alive("name", name="catalog_service_name_unique_alive")]


class HotelService(BaseModel):
    """A service offered in an outlet of a hotel."""

    # The prices are part of it. What was sold stays as it was.
    soft_delete_ignored_relations = ("prices", "charges")

    service = models.ForeignKey(
        Service, models.PROTECT, verbose_name=_("service"), related_name="hotel_services"
    )
    outlet = models.ForeignKey(
        Outlet, models.PROTECT, verbose_name=_("outlet"), related_name="hotel_services"
    )
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("hotel service")
        verbose_name_plural = _("hotel services")
        ordering = ["service__name"]
        constraints = [unique_alive("outlet", "service", name="catalog_hotel_service_unique_alive")]

    def __str__(self) -> str:
        return f"{self.service} - {self.outlet}"

    def price_on(self, day: date, age_group: AgeGroup | None = None) -> Decimal | None:
        """The price for the age group, or the general one if the group has none of its own.

        Chosen in Python: there are few prices and lists prefetch them.
        """
        prices = {price.age_group_id: price.price for price in self.prices.all() if price.covers(day)}
        general = prices.get(None)
        return prices.get(age_group.pk, general) if age_group else general

    @property
    def current_price(self) -> Decimal | None:
        return self.price_on(timezone.localdate())


class ServicePrice(BaseModel):
    """Both days are included; no end means "until changed". No age group means "for everyone else"."""

    hotel_service = models.ForeignKey(
        HotelService, models.PROTECT, verbose_name=_("hotel service"), related_name="prices"
    )
    age_group = models.ForeignKey(
        AgeGroup,
        models.PROTECT,
        verbose_name=_("age group"),
        related_name="service_prices",
        null=True,
        blank=True,
    )
    price = models.DecimalField(
        _("price"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    valid_from = models.DateField(_("from"))
    valid_to = models.DateField(_("until"), null=True, blank=True)

    class Meta:
        verbose_name = _("service price")
        verbose_name_plural = _("service prices")
        ordering = ["-valid_from"]
        constraints = [
            models.CheckConstraint(condition=Q(price__gte=0), name="catalog_price_not_negative"),
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")),
                name="catalog_price_valid_period",
            ),
        ]

    def __str__(self) -> str:
        return str(self.price)

    def covers(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)
