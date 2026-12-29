"""Business rules for room prices. ``save_*`` validate an instance with its new values already set."""

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.exceptions import ProtectedError
from apps.core.services import ensure_unique, restore, save_record, soft_delete
from apps.organizations.models import Property
from apps.rooms.models import RoomType

from .models import (
    MAX_DAYS,
    Adjustment,
    AdjustmentMode,
    ChildDiscount,
    DailyRate,
    OccupancyDiscount,
    PaymentPolicy,
    RateChange,
    RatePlan,
)
from .policies import MAX_STEPS, ShareKind, Terms, conditions, describe

MAX_PERIOD_DAYS = 731
MAX_POLICY_NIGHTS = 30
EXAMPLE_NIGHTS = 3
EXAMPLE_PRICE = Decimal(75)


# --------------------------------------------------------------------------
# Payment and cancellation policies
# --------------------------------------------------------------------------
# What a new hotel starts with. The first one is the default: it asks for nothing in advance.
READY_POLICIES = (
    {
        "name": "Плащане на място",
        "translations": {"en": "Pay at the hotel"},
        "is_default": True,
        "steps": [{"days": 2, "kind": "nights", "value": 1}],
    },
    {
        "name": "Стандартна",
        "translations": {"en": "Standard"},
        "prepay_kind": "nights",
        "prepay_value": 1,
        "prepay_days_before": 7,
        "steps": [{"days": 7, "kind": "nights", "value": 1}],
    },
    {
        "name": "Невъзстановима",
        "translations": {"en": "Non-refundable"},
        "prepay_kind": "whole",
        "prepay_days_after": 1,
        "is_refundable": False,
        "no_show_kind": "whole",
        "no_show_value": 0,
    },
)


def create_ready_policies(hotel: Property) -> None:
    for values in READY_POLICIES:
        save_policy(PaymentPolicy(property=hotel, **values))


def _check_share(kind: str, value: int, field: str) -> int:
    """The value as it is stored: 0 where there is nothing to count."""
    if kind == ShareKind.NIGHTS and not 1 <= value <= MAX_POLICY_NIGHTS:
        raise ValidationError({field: _("Enter from 1 to %(limit)s nights.") % {"limit": MAX_POLICY_NIGHTS}})
    if kind == ShareKind.PERCENT and not 1 <= value <= 100:
        raise ValidationError({field: _("Enter from 1 to 100 percent.")})
    return value if kind in (ShareKind.NIGHTS, ShareKind.PERCENT) else 0


def check_terms(policy: PaymentPolicy) -> None:
    """Checks the conditions and clears what does not apply."""
    policy.prepay_value = _check_share(policy.prepay_kind, policy.prepay_value, "prepay_value")
    if policy.prepay_kind == ShareKind.NONE:
        policy.prepay_days_after = policy.prepay_days_before = None
        policy.release_unpaid = False
    elif policy.prepay_days_after is None and policy.prepay_days_before is None:
        raise ValidationError({"prepay_days_before": _("Enter until when the prepayment is due.")})
    if policy.prepay_kind not in (ShareKind.NIGHTS, ShareKind.PERCENT):
        policy.rest_days_before = None
    elif None not in (policy.rest_days_before, policy.prepay_days_before):
        if policy.rest_days_before > policy.prepay_days_before:
            raise ValidationError({"rest_days_before": _("The rest cannot be due before the prepayment.")})

    if not policy.is_refundable:
        policy.steps = []
        policy.no_show_kind, policy.no_show_value = ShareKind.WHOLE, 0
        return
    policy.no_show_value = _check_share(policy.no_show_kind, policy.no_show_value, "no_show_value")
    if not 1 <= len(policy.steps) <= MAX_STEPS:
        raise ValidationError({"steps": _("Enter from 1 to %(limit)s steps.") % {"limit": MAX_STEPS}})
    steps = [
        {
            "days": step["days"],
            "kind": str(step["kind"]),
            "value": _check_share(step["kind"], step["value"], "steps"),
        }
        for step in policy.steps
    ]
    if len({step["days"] for step in steps}) < len(steps):
        raise ValidationError({"steps": _("Two steps begin on the same day.")})
    if any(not 0 <= step["days"] <= MAX_DAYS for step in steps):
        raise ValidationError({"steps": _("The days before the arrival are too many.")})
    policy.steps = sorted(steps, key=lambda step: -step["days"])


@transaction.atomic
def save_policy(policy: PaymentPolicy) -> None:
    check_terms(policy)
    Property.all_objects.select_for_update().get(pk=policy.property_id)
    ensure_unique(PaymentPolicy, "name", policy.name, exclude_pk=policy.pk, property=policy.property_id)
    others = PaymentPolicy.objects.filter(property=policy.property_id, is_default=True).exclude(pk=policy.pk)
    previous = others.first()
    if not policy.is_default and previous is None:
        if policy.pk:
            raise ValidationError({"is_default": _("Choose another default policy instead.")})
        policy.is_default = True  # the first one of the hotel
    if policy.is_default and not policy.is_active:
        raise ValidationError({"is_active": _("The default policy must be active.")})
    save_record(policy)
    if policy.is_default and previous:
        previous.is_default = False
        save_record(previous)


def delete_policy(policy: PaymentPolicy) -> None:
    if policy.is_default:
        raise ProtectedError(_("Choose another default policy first."), code="default_policy")
    soft_delete(policy)


@transaction.atomic
def restore_policy(policy: PaymentPolicy) -> None:
    Property.all_objects.select_for_update().get(pk=policy.property_id)
    restore(policy)


def preview(terms: Terms) -> dict:
    """The conditions in words, and what they mean for three nights that are booked today."""
    today = timezone.localdate()
    furthest = max([terms.days_before or 0, *(step.days for step in terms.steps)])
    arrival = today + timedelta(days=max(60, furthest + 30))
    nights = [EXAMPLE_PRICE] * EXAMPLE_NIGHTS
    return {
        "description": describe(terms),
        "example": {
            "arrival": arrival,
            "departure": arrival + timedelta(days=EXAMPLE_NIGHTS),
            "night_price": EXAMPLE_PRICE,
            "total": sum(nights),
            "conditions": conditions(terms, nights, arrival=arrival, booked_on=today),
        },
    }


def check_policy_choice(policy: PaymentPolicy, hotel_id: int) -> None:
    if policy.property_id != hotel_id:
        raise ValidationError({"policy": _("The policy belongs to another hotel.")})
    if not policy.is_active:
        raise ValidationError({"policy": _("It is not active.")})


def default_policy(hotel_id: int) -> PaymentPolicy | None:
    return PaymentPolicy.objects.filter(property=hotel_id, is_default=True).first()


def policy_of(plan: RatePlan) -> PaymentPolicy | None:
    return plan.policy or default_policy(plan.property_id)


def terms_of(policy: PaymentPolicy | None) -> Terms:
    return policy.terms() if policy else Terms()


# --------------------------------------------------------------------------
# Plans
# --------------------------------------------------------------------------
def save_rate_plan(plan: RatePlan) -> None:
    previous = RatePlan.objects.filter(pk=plan.pk).first()
    # An unchanged meal plan is accepted: deactivating it must not block the existing records.
    unchanged = previous and previous.meal_plan_id == plan.meal_plan_id
    if not unchanged and not plan.meal_plan.is_active:
        raise ValidationError({"meal_plan": _("This meal plan is not active.")})
    if plan.policy and not (previous and previous.policy_id == plan.policy_id):
        check_policy_choice(plan.policy, plan.property_id)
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
