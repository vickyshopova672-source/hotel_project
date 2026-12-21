"""The public page where guests ask for a room, one for every hotel."""

from django.core.validators import MaxValueValidator, MinValueValidator, URLValidator
from django.db import models
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

from apps.core.models import AuthoredModel, TimeStampedModel
from apps.organizations.models import Property
from apps.pricing.models import RatePlan


class BookingPage(TimeStampedModel, AuthoredModel):
    property = models.OneToOneField(Property, models.PROTECT, related_name="booking_page", primary_key=True)
    is_open = models.BooleanField(_("open"), default=False)
    # The address of the page: /book/<slug>
    slug = models.SlugField(_("address"), max_length=60, unique=True)
    # Only these are shown: a plan may be agreed with an agency.
    rate_plans = models.ManyToManyField(RatePlan, verbose_name=_("rate plans"), related_name="+", blank=True)
    hold_days = models.PositiveSmallIntegerField(
        _("days for an answer"), default=2, validators=[MinValueValidator(1), MaxValueValidator(14)]
    )
    notify_email = models.EmailField(_("e-mail for new requests"), blank=True)
    privacy_url = models.URLField(
        _("privacy policy"), blank=True, validators=[URLValidator(schemes=["http", "https"])]
    )

    history = HistoricalRecords(m2m_fields=[rate_plans])

    class Meta:
        verbose_name = _("booking page")
        verbose_name_plural = _("booking pages")

    def __str__(self) -> str:
        return self.slug
