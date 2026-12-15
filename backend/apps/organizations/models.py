"""Own companies, hotels and how they relate.

    Company --< BankAccount
    Company --< InvoiceBook >-- (optional) Property
    Property --< PropertyOperator >-- Company     who runs which activity, and when
    Property --< Building
    Property --< Outlet >-- Company               reception, spa, restaurant, ...
    User --- UserAccess >-- Company / Property    employer and what the user may work with

Note: the hotel is called ``Property`` (it may also be a guest house etc.). The foreign
keys named ``property`` hide the builtin inside these classes: do not use ``@property`` there.
"""

from datetime import time

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuthoredModel, BaseModel, TimeStampedModel, unique_alive
from apps.nomenclatures.models import country_code, currency_code

MAX_INVOICE_NUMBER = 9_999_999_999  # 10 digits by law


class ContactModel(models.Model):
    # Codes from the nomenclature of countries (checked in the services).
    country = models.CharField(_("country"), max_length=2, default="BG", validators=[country_code])
    city = models.CharField(_("city"), max_length=100, blank=True)
    postal_code = models.CharField(_("postal code"), max_length=20, blank=True)
    address = models.CharField(_("address"), max_length=255, blank=True)
    phone = models.CharField(_("phone"), max_length=50, blank=True)
    email = models.EmailField(_("email"), blank=True)
    website = models.URLField(_("website"), blank=True)

    class Meta:
        abstract = True


# --------------------------------------------------------------------------
# Companies
# --------------------------------------------------------------------------
class Company(BaseModel, ContactModel):
    """One of our own legal entities (clients and suppliers are a separate module)."""

    # Checked in the service, with a clearer rule: only active users count.
    soft_delete_ignored_relations = ("employees",)

    name = models.CharField(_("name"), max_length=200)
    name_latin = models.CharField(_("name in Latin letters"), max_length=200, blank=True)
    eik = models.CharField(_("company number"), max_length=20)
    vat_number = models.CharField(_("VAT number"), max_length=20, blank=True)
    manager_name = models.CharField(_("manager"), max_length=200, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        verbose_name = _("company")
        verbose_name_plural = _("companies")
        ordering = ["name"]
        constraints = [unique_alive("eik", name="org_company_eik_unique_alive")]

    def __str__(self) -> str:
        return self.name


class BankAccount(BaseModel):
    company = models.ForeignKey(Company, models.PROTECT, related_name="bank_accounts")
    bank_name = models.CharField(_("bank"), max_length=100)
    iban = models.CharField("IBAN", max_length=34)
    bic = models.CharField("BIC", max_length=11, blank=True)
    currency = models.CharField(_("currency"), max_length=3, default="EUR", validators=[currency_code])
    is_default = models.BooleanField(_("default"), default=False)

    class Meta:
        verbose_name = _("bank account")
        verbose_name_plural = _("bank accounts")
        ordering = ["-is_default", "bank_name"]
        constraints = [unique_alive("iban", name="org_bank_account_iban_unique_alive")]

    def __str__(self) -> str:
        return f"{self.bank_name} {self.iban}"


# --------------------------------------------------------------------------
# Hotels
# --------------------------------------------------------------------------
class PropertyType(models.TextChoices):
    HOTEL = "hotel", _("Hotel")
    APART_HOTEL = "apart_hotel", _("Apart-hotel")
    GUEST_HOUSE = "guest_house", _("Guest house")
    HOSTEL = "hostel", _("Hostel")
    APARTMENTS = "apartments", _("Apartments")
    VILLA = "villa", _("Villa")
    OTHER = "other", _("Other")


class Property(BaseModel, ContactModel):
    name = models.CharField(_("name"), max_length=200)
    name_latin = models.CharField(_("name in Latin letters"), max_length=200, blank=True)
    property_type = models.CharField(
        _("type"), max_length=20, choices=PropertyType.choices, default=PropertyType.HOTEL
    )
    stars = models.PositiveSmallIntegerField(
        _("stars"), null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    registration_number = models.CharField(_("registration number"), max_length=50, blank=True)
    check_in_time = models.TimeField(_("check-in from"), default=time(14))
    check_out_time = models.TimeField(_("check-out until"), default=time(12))
    is_active = models.BooleanField(_("active"), default=True)
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        verbose_name = _("hotel")
        verbose_name_plural = _("hotels")
        ordering = ["name"]
        constraints = [unique_alive("name", name="org_property_name_unique_alive")]

    def __str__(self) -> str:
        return self.name


class Activity(models.TextChoices):
    ACCOMMODATION = "accommodation", _("Accommodation")
    FOOD = "food", _("Food and beverage")
    SPA = "spa", _("Spa and wellness")
    EVENTS = "events", _("Events and conferences")
    OTHER = "other", _("Other")


class PropertyOperator(BaseModel):
    """Which company runs an activity in a hotel, from when until when."""

    property = models.ForeignKey(Property, models.PROTECT, related_name="operators")
    company = models.ForeignKey(Company, models.PROTECT, related_name="operated_properties")
    activity = models.CharField(_("activity"), max_length=20, choices=Activity.choices)
    valid_from = models.DateField(_("from"))
    valid_to = models.DateField(_("until"), null=True, blank=True)

    class Meta:
        verbose_name = _("hotel operator")
        verbose_name_plural = _("hotel operators")
        ordering = ["activity", "-valid_from"]
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")),
                name="org_operator_valid_period",
            )
        ]

    def __str__(self) -> str:
        return f"{self.company} - {self.get_activity_display()}"


class Building(BaseModel):
    property = models.ForeignKey(Property, models.PROTECT, related_name="buildings")
    name = models.CharField(_("name"), max_length=100)
    description = models.CharField(_("description"), max_length=500, blank=True)

    class Meta:
        verbose_name = _("building")
        verbose_name_plural = _("buildings")
        ordering = ["name"]
        constraints = [unique_alive("property", "name", name="org_building_name_unique_alive")]

    def __str__(self) -> str:
        return self.name


class OutletType(models.TextChoices):
    RECEPTION = "reception", _("Reception")
    SPA = "spa", _("Spa centre")
    RESTAURANT = "restaurant", _("Restaurant")
    BAR = "bar", _("Bar")
    SHOP = "shop", _("Shop")
    OTHER = "other", _("Other")


class Outlet(BaseModel):
    """A place in the hotel where sales are made; ``company`` is the seller there."""

    property = models.ForeignKey(Property, models.PROTECT, related_name="outlets")
    company = models.ForeignKey(Company, models.PROTECT, related_name="outlets")
    name = models.CharField(_("name"), max_length=100)
    outlet_type = models.CharField(_("type"), max_length=20, choices=OutletType.choices)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("outlet")
        verbose_name_plural = _("outlets")
        ordering = ["name"]
        constraints = [unique_alive("property", "name", name="org_outlet_name_unique_alive")]

    def __str__(self) -> str:
        return self.name


class InvoiceBook(BaseModel):
    """A range of invoice numbers ("кочан"). Ranges of one company never overlap."""

    company = models.ForeignKey(Company, models.PROTECT, related_name="invoice_books")
    property = models.ForeignKey(
        Property, models.PROTECT, related_name="invoice_books", null=True, blank=True
    )
    name = models.CharField(_("name"), max_length=100)
    start_number = models.BigIntegerField(_("first number"))
    end_number = models.BigIntegerField(_("last number"))
    # end_number + 1 means that the book is used up.
    next_number = models.BigIntegerField(_("next number"))
    # Set by ``take_invoice_number``. Numbers and dates of the documents must go up together.
    last_issued_on = models.DateField(_("last document on"), null=True, blank=True, editable=False)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("invoice book")
        verbose_name_plural = _("invoice books")
        ordering = ["start_number"]
        constraints = [
            unique_alive("company", "name", name="org_invoice_book_name_unique_alive"),
            models.CheckConstraint(
                condition=Q(
                    start_number__gte=1,
                    end_number__gte=F("start_number"),
                    end_number__lte=MAX_INVOICE_NUMBER,
                ),
                name="org_invoice_book_valid_range",
            ),
            models.CheckConstraint(
                condition=Q(next_number__gte=F("start_number"), next_number__lte=F("end_number") + 1),
                name="org_invoice_book_next_in_range",
            ),
        ]

    def __str__(self) -> str:
        return self.name


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------
class UserAccess(TimeStampedModel, AuthoredModel):
    """Where a user works. A user without this record has access to no company or hotel.

    Roles say WHAT a user may do; this says for WHICH companies and hotels.
    Changes are recorded in the audit log.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, models.CASCADE, related_name="access")
    full_access = models.BooleanField(_("all companies and hotels"), default=False)
    employer = models.ForeignKey(
        Company, models.PROTECT, verbose_name=_("employer"), related_name="employees", null=True, blank=True
    )
    # Other companies for which the user may issue documents.
    companies = models.ManyToManyField(Company, related_name="+", blank=True)
    properties = models.ManyToManyField(Property, related_name="+", blank=True)

    class Meta:
        verbose_name = _("user access")
        verbose_name_plural = _("user access")

    def __str__(self) -> str:
        return str(self.user)
