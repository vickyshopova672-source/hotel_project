"""Business rules for services. ``save_*`` validate an instance with its new values already set."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from apps.core.services import restore, save_record

from .models import HotelService, ServicePrice


def save_hotel_service(hotel_service: HotelService) -> None:
    previous = HotelService.objects.filter(pk=hotel_service.pk).select_related("outlet").first()
    if previous and previous.outlet.property_id != hotel_service.outlet.property_id:
        raise ValidationError({"outlet": _("The outlet belongs to another hotel.")})
    # An unchanged service is accepted: deactivating it must not block the existing records.
    unchanged = previous and previous.service_id == hotel_service.service_id
    if not unchanged and not hotel_service.service.is_active:
        raise ValidationError({"service": _("This service is not active.")})
    same = HotelService.objects.filter(service=hotel_service.service_id, outlet=hotel_service.outlet_id)
    if same.exclude(pk=hotel_service.pk).exists():
        raise ValidationError({"service": _("The service is already offered in this outlet.")})
    save_record(hotel_service)


# --------------------------------------------------------------------------
# Prices: at most one for a day and an age group
# --------------------------------------------------------------------------
def _other_prices(price: ServicePrice):
    return ServicePrice.objects.filter(
        hotel_service=price.hotel_service_id, age_group=price.age_group_id
    ).exclude(pk=price.pk)


def _lock_hotel_service(price: ServicePrice) -> None:
    # So that two simultaneous requests cannot both pass the check.
    HotelService.all_objects.select_for_update().get(pk=price.hotel_service_id)


def _check_price_overlap(price: ServicePrice) -> None:
    clash = _other_prices(price).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=price.valid_from))
    if price.valid_to:
        clash = clash.filter(valid_from__lte=price.valid_to)
    if clash.exists():
        raise ValidationError({"valid_from": _("There is already a price for this period.")})


def _end_previous_price(price: ServicePrice) -> None:
    """A new price "until changed" replaces the previous one of this kind from its first day."""
    previous = _other_prices(price).filter(valid_to__isnull=True, valid_from__lt=price.valid_from).first()
    if previous:
        previous.valid_to = price.valid_from - timedelta(days=1)
        save_record(previous)


@transaction.atomic
def save_price(price: ServicePrice) -> None:
    if price.valid_to and price.valid_to < price.valid_from:
        raise ValidationError({"valid_to": _("The end date is before the start date.")})
    _lock_hotel_service(price)
    if price.pk is None and price.valid_to is None:
        _end_previous_price(price)
    _check_price_overlap(price)
    save_record(price)


@transaction.atomic
def restore_price(price: ServicePrice) -> None:
    _lock_hotel_service(price)
    _check_price_overlap(price)
    restore(price)
