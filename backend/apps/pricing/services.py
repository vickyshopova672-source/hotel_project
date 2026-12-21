"""Business rules for room prices. ``save_*`` validate an instance with its new values already set."""

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from apps.core.services import ensure_unique, restore, save_record
from apps.rooms.models import RoomType

from .models import (
    Adjustment,
    AdjustmentMode,
    ChildDiscount,
    DailyRate,
    OccupancyDiscount,
    RateChange,
    RatePlan,
)

MAX_PERIOD_DAYS = 731


# --------------------------------------------------------------------------
# Plans
# --------------------------------------------------------------------------
def save_rate_plan(plan: RatePlan) -> None:
    previous = RatePlan.objects.filter(pk=plan.pk).first()
    # An unchanged meal plan is accepted: deactivating it must not block the existing records.
    unchanged = previous and previous.meal_plan_id == plan.meal_plan_id
    if not unchanged and not plan.meal_plan.is_active:
        raise ValidationError({"meal_plan": _("This meal plan is not active.")})
    if not plan.is_refundable:
        plan.free_cancellation_days = 0
    for field in ("name", "code"):
        value = getattr(plan, field)
        ensure_unique(RatePlan, field, value, exclude_pk=plan.pk, property=plan.property_id)
    save_record(plan)


def _lock_plan(plan_id: int) -> None:
    # So that two simultaneous requests cannot both pass the checks below.
    RatePlan.all_objects.select_for_update().get(pk=plan_id)


# --------------------------------------------------------------------------
# Daily prices
# --------------------------------------------------------------------------
def check_period(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise ValidationError({"date_to": _("The end date is before the start date.")})
    if (date_to - date_from).days >= MAX_PERIOD_DAYS:
        raise ValidationError({"date_to": _("The period is longer than two years.")})


@transaction.atomic
def set_prices(
    plan: RatePlan,
    *,
    date_from: date,
    date_to: date,
    weekdays: Iterable[int],
    prices: dict[RoomType, Decimal | None],
) -> int:
    """The same price for all given weekdays (1 = Monday) of a period; None stops the sale.

    Replaces the prices that are already there. Returns the number of nights.
    """
    check_period(date_from, date_to)
    if any(room_type.property_id != plan.property_id for room_type in prices):
        raise ValidationError({"prices": _("The room type belongs to another hotel.")})
    weekdays = sorted(set(weekdays))
    period = (date_from + timedelta(days=number) for number in range((date_to - date_from).days + 1))
    days = [day for day in period if day.isoweekday() in weekdays]
    if not days:
        raise ValidationError({"weekdays": _("The period has no such weekdays.")})

    _lock_plan(plan.pk)
    for room_type, price in prices.items():
        rates = DailyRate.objects.filter(rate_plan=plan, room_type=room_type, day__in=days)
        existing = set(rates.values_list("day", flat=True))
        rates.update(price=price)
        DailyRate.objects.bulk_create(
            DailyRate(rate_plan=plan, room_type=room_type, day=day, price=price)
            for day in days
            if day not in existing
        )
        RateChange.objects.create(
            rate_plan=plan,
            room_type=room_type,
            date_from=date_from,
            date_to=date_to,
            weekdays=weekdays,
            price=price,
        )
    return len(days)


# --------------------------------------------------------------------------
# Discounts and charges: at most one for a day, or one for the whole year
# --------------------------------------------------------------------------
def _check_adjustment_overlap(adjustment: Adjustment) -> None:
    _lock_plan(adjustment.rate_plan_id)
    subject = type(adjustment)._meta.get_field(adjustment.subject_field).attname
    same = (
        type(adjustment)
        .objects.filter(
            rate_plan=adjustment.rate_plan_id,
            room_type=adjustment.room_type_id,
            **{subject: getattr(adjustment, subject)},
        )
        .exclude(pk=adjustment.pk)
    )
    if adjustment.valid_from is None:
        if same.filter(valid_from__isnull=True).exists():
            raise ValidationError({adjustment.subject_field: _("There is already one for the whole year.")})
        return
    clash = same.filter(Q(valid_to__isnull=True) | Q(valid_to__gte=adjustment.valid_from))
    clash = clash.filter(valid_from__isnull=False)
    if adjustment.valid_to:
        clash = clash.filter(valid_from__lte=adjustment.valid_to)
    if clash.exists():
        raise ValidationError({"valid_from": _("There is already one for this period.")})


@transaction.atomic
def save_adjustment(adjustment: Adjustment) -> None:
    room_type = adjustment.room_type
    if room_type and room_type.property_id != adjustment.rate_plan.property_id:
        raise ValidationError({"room_type": _("The room type belongs to another hotel.")})
    if isinstance(adjustment, OccupancyDiscount) and room_type:
        if adjustment.guests >= room_type.standard_occupancy:
            raise ValidationError({"guests": _("Must be less than the standard occupancy of the room type.")})
    if isinstance(adjustment, ChildDiscount) and adjustment.age_group.to_age is None:
        raise ValidationError({"age_group": _("This is the age group of the adults.")})
    if adjustment.mode == AdjustmentMode.PERCENT and adjustment.value > 100:
        raise ValidationError({"value": _("The percent cannot be more than 100.")})
    if adjustment.valid_to and not adjustment.valid_from:
        raise ValidationError({"valid_from": _("Enter the start date too.")})
    if adjustment.valid_to and adjustment.valid_to < adjustment.valid_from:
        raise ValidationError({"valid_to": _("The end date is before the start date.")})
    _check_adjustment_overlap(adjustment)
    save_record(adjustment)


@transaction.atomic
def restore_adjustment(adjustment: Adjustment) -> None:
    _check_adjustment_overlap(adjustment)
    restore(adjustment)
