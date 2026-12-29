"""Prices of the rooms.

    Property --< RatePlan >-- MealPlan        "Bed and breakfast", "Non-refundable"
    Property --< PaymentPolicy --< RatePlan   when it is paid and what a cancellation costs
    RatePlan + RoomType --< DailyRate         the price of the room for one night
    RatePlan --< OccupancyDiscount            fewer guests than the regular places
    RatePlan --< ExtraPersonCharge            every guest above them, by age group
    RatePlan --< ChildDiscount                children on the regular places, by age group
    RatePlan --< RateChange                   who set which prices and when

A daily price is for the whole room with its regular places taken (``RoomType.standard_occupancy``).
How it all adds up to the price of a stay is in ``calculator.py``, what a policy means in ``policies.py``.
Prices are in euro and include VAT.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from apps.core.context import get_current_user
from apps.core.models import BaseModel, PublicIdModel, unique_alive
from apps.nomenclatures.models import AgeGroup, MealPlan, Nomenclature
from apps.organizations.models import Property
from apps.rooms.models import MAX_GUESTS, RoomType

from .policies import CENT, Share, ShareKind, Step, Terms

MAX_DAYS = 365


class PriceField(models.DecimalField):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **{"max_digits": 10, "decimal_places": 2, **kwargs})


class LatePenalty(models.TextChoices):
    """What a guest pays who cancels after the free term."""

    FIRST_NIGHT = "first_night", _("The first night")
    WHOLE_STAY = "whole_stay", _("The whole stay")


class PaymentPolicy(Nomenclature):
    """Reservations keep a copy of the conditions: a change is only for those made after it."""

    property = models.ForeignKey(Property, models.PROTECT, related_name="payment_policies")
    # For the rate plans that have no policy of their own. Every hotel with policies has exactly one.
    is_default = models.BooleanField(_("used by default"), default=False)

    prepay_kind = models.CharField(
        _("prepayment"), max_length=10, choices=ShareKind.choices, default=ShareKind.NONE
    )
    prepay_value = models.PositiveSmallIntegerField(_("nights or percent"), default=0)
    prepay_days_after = models.PositiveSmallIntegerField(
        _("due, days after the reservation"), null=True, blank=True, validators=[MaxValueValidator(MAX_DAYS)]
    )
    prepay_days_before = models.PositiveSmallIntegerField(
        _("due, days before the arrival"), null=True, blank=True, validators=[MaxValueValidator(MAX_DAYS)]
    )

    release_unpaid = models.BooleanField(_("given up if the prepayment is not paid in time"), default=False)
    # The rest of the price; empty: on arrival. Nothing follows if it is late, the system only reminds.
    rest_days_before = models.PositiveSmallIntegerField(
        _("the rest is due, days before the arrival"),
        null=True,
        blank=True,
        validators=[MaxValueValidator(MAX_DAYS)],
    )

    is_refundable = models.BooleanField(_("refundable"), default=True)
    # [{"days": 7, "kind": "nights", "value": 1}]: the cost of a cancellation later than 7 days before.
    steps = models.JSONField(_("cost of a late cancellation"), default=list, blank=True)
    no_show_kind = models.CharField(
        _("cost of a no-show"), max_length=10, choices=ShareKind.choices, default=ShareKind.NIGHTS
    )
    no_show_value = models.PositiveSmallIntegerField(_("nights or percent"), default=1)

    class Meta:
        verbose_name = _("payment and cancellation policy")
        verbose_name_plural = _("payment and cancellation policies")
        ordering = ["name"]
        constraints = [unique_alive("property", "name", name="pricing_policy_name_unique_alive")]

    def terms(self) -> Terms:
        return Terms(
            prepay=Share(self.prepay_kind, self.prepay_value),
            days_after=self.prepay_days_after,
            days_before=self.prepay_days_before,
            release_unpaid=self.release_unpaid,
            rest_days_before=self.rest_days_before,
            is_refundable=self.is_refundable,
            steps=tuple(Step(step["days"], Share(step["kind"], step["value"])) for step in self.steps),
            no_show=Share(self.no_show_kind, self.no_show_value),
        )


class RatePlan(Nomenclature):
    """Conditions under which rooms are sold. Each plan has prices of its own."""

    # All of them are parts of the plan.
    soft_delete_ignored_relations = (
        "daily_rates",
        "rate_changes",
        "occupancy_discounts",
        "extra_person_charges",
        "child_discounts",
    )

    property = models.ForeignKey(Property, models.PROTECT, related_name="rate_plans")
    code = models.CharField(_("code"), max_length=10)
    meal_plan = models.ForeignKey(
        MealPlan, models.PROTECT, verbose_name=_("meal plan"), related_name="rate_plans"
    )
    policy = models.ForeignKey(
        PaymentPolicy,
        models.PROTECT,
        verbose_name=_("payment and cancellation policy"),
        related_name="rate_plans",
        null=True,
        blank=True,
        help_text="Empty: the default one of the hotel.",
    )
    # Not used since there are policies: the three fields below wait to be removed.
    is_refundable = models.BooleanField(_("refundable"), default=True)
    free_cancellation_days = models.PositiveSmallIntegerField(
        _("free cancellation, days before arrival"), default=0
    )
    late_penalty = models.CharField(
        _("penalty for a late cancellation"),
        max_length=20,
        choices=LatePenalty.choices,
        default=LatePenalty.FIRST_NIGHT,
    )
    description = models.TextField(_("description"), blank=True)

    class Meta:
        verbose_name = _("rate plan")
        verbose_name_plural = _("rate plans")
        ordering = ["name"]
        constraints = [
            unique_alive("property", "code", name="pricing_plan_code_unique_alive"),
            unique_alive("property", "name", name="pricing_plan_name_unique_alive"),
        ]


class DailyRate(models.Model):
    """No price means that the room is not sold that night.

    Not a ``BaseModel``: there are very many rows, and ``RateChange`` is their history.
    Written only by ``services.set_prices``.
    """

    rate_plan = models.ForeignKey(RatePlan, models.PROTECT, related_name="daily_rates")
    room_type = models.ForeignKey(RoomType, models.PROTECT, related_name="daily_rates")
    day = models.DateField(_("night of"))
    price = PriceField(_("price"), null=True)

    class Meta:
        verbose_name = _("daily price")
        verbose_name_plural = _("daily prices")
        constraints = [
            models.UniqueConstraint(
                fields=["rate_plan", "room_type", "day"], name="pricing_daily_rate_unique"
            ),
            models.CheckConstraint(
                condition=Q(price__isnull=True) | Q(price__gt=0), name="pricing_daily_rate_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.day}: {self.price}"


class RateChange(PublicIdModel):
    """One use of the season tool for one room type. Only added, never changed."""

    rate_plan = models.ForeignKey(RatePlan, models.PROTECT, related_name="rate_changes")
    room_type = models.ForeignKey(RoomType, models.PROTECT, related_name="rate_changes")
    date_from = models.DateField(_("from"))
    date_to = models.DateField(_("until"))
    weekdays = models.JSONField(_("weekdays"))  # 1 = Monday ... 7 = Sunday
    price = PriceField(_("price"), null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="+", null=True, default=get_current_user
    )

    class Meta:
        verbose_name = _("price change")
        verbose_name_plural = _("price changes")
        ordering = ["-id"]

    def __str__(self) -> str:
        return f"{self.date_from} - {self.date_to}: {self.price}"


class AdjustmentMode(models.TextChoices):
    PERCENT = "percent", _("Percent of the room price")
    AMOUNT = "amount", _("Amount per night")


class Adjustment(BaseModel):
    """Changes the daily price depending on the guests.

    Without a room type it is for all types, without dates for the whole year. The more
    precise one is used: first by room type, then by dates.
    """

    mode = models.CharField(_("calculated as"), max_length=10, choices=AdjustmentMode.choices)
    value = PriceField(_("value"), validators=[MinValueValidator(0)])
    valid_from = models.DateField(_("from"), null=True, blank=True)
    valid_to = models.DateField(_("until"), null=True, blank=True)

    # The field that, with the plan and the room type, says what the adjustment is for.
    subject_field = ""

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(value__gte=0) & (Q(mode=AdjustmentMode.AMOUNT) | Q(value__lte=100)),
                name="pricing_%(class)s_value",
            ),
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")),
                name="pricing_%(class)s_period",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.value}%" if self.mode == AdjustmentMode.PERCENT else str(self.value)

    def covers(self, day: date) -> bool:
        return (self.valid_from is None or self.valid_from <= day) and (
            self.valid_to is None or day <= self.valid_to
        )

    def amount_of(self, room_price: Decimal) -> Decimal:
        if self.mode == AdjustmentMode.AMOUNT:
            return self.value
        return (room_price * self.value / 100).quantize(CENT, ROUND_HALF_UP)


class OccupancyDiscount(Adjustment):
    rate_plan = models.ForeignKey(RatePlan, models.PROTECT, related_name="occupancy_discounts")
    room_type = models.ForeignKey(
        RoomType,
        models.PROTECT,
        verbose_name=_("room type"),
        related_name="occupancy_discounts",
        null=True,
        blank=True,
    )
    guests = models.PositiveSmallIntegerField(_("guests"), validators=[MinValueValidator(1)])

    subject_field = "guests"

    class Meta(Adjustment.Meta):
        verbose_name = _("discount for fewer guests")
        verbose_name_plural = _("discounts for fewer guests")


class ExtraPersonCharge(Adjustment):
    """Zero means that the guest is free and does not count when the price is calculated."""

    rate_plan = models.ForeignKey(RatePlan, models.PROTECT, related_name="extra_person_charges")
    room_type = models.ForeignKey(
        RoomType,
        models.PROTECT,
        verbose_name=_("room type"),
        related_name="extra_person_charges",
        null=True,
        blank=True,
    )
    age_group = models.ForeignKey(
        AgeGroup, models.PROTECT, verbose_name=_("age group"), related_name="extra_person_charges"
    )
    # So many extra guests of the age group are included in the price, the next ones pay.
    free_guests = models.PositiveSmallIntegerField(
        _("the first extra guests are free"), default=0, validators=[MaxValueValidator(MAX_GUESTS)]
    )

    subject_field = "age_group"

    class Meta(Adjustment.Meta):
        verbose_name = _("charge for an extra guest")
        verbose_name_plural = _("charges for extra guests")


class ChildDiscount(Adjustment):
    """For a child on a regular place. The percent is of the price of that place, in whole euro."""

    rate_plan = models.ForeignKey(RatePlan, models.PROTECT, related_name="child_discounts")
    room_type = models.ForeignKey(
        RoomType,
        models.PROTECT,
        verbose_name=_("room type"),
        related_name="child_discounts",
        null=True,
        blank=True,
    )
    age_group = models.ForeignKey(
        AgeGroup, models.PROTECT, verbose_name=_("age group"), related_name="child_discounts"
    )

    subject_field = "age_group"

    class Meta(Adjustment.Meta):
        verbose_name = _("discount for a child")
        verbose_name_plural = _("discounts for children")

    def amount_for(self, room_price: Decimal, places: int) -> Decimal:
        """``places`` are the regular ones of the room. Rounded once, at the end."""
        if self.mode == AdjustmentMode.AMOUNT:
            return self.value
        return (room_price * self.value / (100 * places)).quantize(Decimal(1), ROUND_HALF_UP)
