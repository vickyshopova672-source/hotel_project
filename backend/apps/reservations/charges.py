"""Services and penalties of a reservation, besides the nights.

A service gets its price from the price list of the outlet that sells it, for the day and the age
group. A penalty is proposed from the conditions of the rate plan. Another price needs a reason;
the right for it is checked in the API, like for the agreed price of a room.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.catalog.models import Unit
from apps.core.exceptions import ConflictError, ForbiddenError
from apps.core.languages import in_every_language
from apps.core.services import save_record
from apps.nomenclatures.models import VatCategory
from apps.pricing.models import CENT, LatePenalty

from .models import Charge, ChargeKind, Reservation, ReservedRoom, Status


def _day(value: date) -> str:
    return date_format(value, "d.m.Y")  # the same in every language


def invoiced_ids(reservation: Reservation) -> set[int]:
    """In a draft or in an invoice that has not been returned with a credit note."""
    from apps.invoicing.from_reservation import invoiced_charges  # invoicing builds on reservations

    return invoiced_charges(reservation)


def is_invoiced(charge: Charge) -> bool:
    return charge.pk in invoiced_ids(charge.reservation)


def _check_open(charge: Charge) -> None:
    if charge.is_cancelled:
        raise ConflictError(_("The charge is cancelled."), code="charge_cancelled")
    if charge.pk and is_invoiced(charge):
        raise ConflictError(
            _("The charge is already in an invoice. Correct it with a credit note."), code="charge_invoiced"
        )


def _check_price(charge: Charge, previous: Charge | None, may_change_price: bool) -> None:
    if charge.unit_price is None:
        if charge.list_price is None:
            raise ValidationError(
                {"unit_price": _("The service has no price on %(day)s.") % {"day": _day(charge.day)}}
            )
        charge.unit_price = charge.list_price
    if charge.unit_price == charge.list_price:
        charge.price_reason = ""
    else:
        kept = previous is not None and previous.unit_price == charge.unit_price
        if not kept and not may_change_price:
            raise ForbiddenError(_("You are not allowed to change the calculated price."))
        if not charge.price_reason.strip():
            raise ValidationError({"price_reason": _("Enter the reason for the price.")})
    charge.amount = (charge.quantity * charge.unit_price).quantize(CENT, ROUND_HALF_UP)


# --------------------------------------------------------------------------
# Services
# --------------------------------------------------------------------------
def _check_service(charge: Charge, previous: Charge | None) -> None:
    offer = charge.hotel_service
    if offer is None:
        raise ValidationError({"hotel_service": _("Choose the service.")})
    if offer.outlet.property_id != charge.reservation.property_id:
        raise ValidationError({"hotel_service": _("The service is sold in another hotel.")})
    unchanged = previous and previous.hotel_service_id == offer.pk
    if not unchanged and not (offer.is_active and offer.service.is_active):
        raise ValidationError({"hotel_service": _("It is not active.")})
    room = charge.reserved_room
    if room and room.reservation_id != charge.reservation_id:
        raise ValidationError({"reserved_room": _("The room is from another reservation.")})


@transaction.atomic
def save_service(charge: Charge, *, may_change_price: bool = True) -> None:
    """``unit_price`` None takes the price from the price list."""
    Reservation.objects.select_for_update().get(pk=charge.reservation_id)
    previous = Charge.objects.filter(pk=charge.pk).first()
    if previous:
        _check_open(previous)
    if charge.reservation.is_deleted:
        raise ConflictError(_("The reservation is deleted."), code="reservation_deleted")
    _check_service(charge, previous)
    service = charge.hotel_service.service
    charge.kind = ChargeKind.SERVICE
    charge.company = charge.hotel_service.outlet.company
    charge.unit = service.unit
    charge.vat_category = service.vat_category
    charge.description = service.name
    charge.translations = {language: name for language, name in service.translations.items() if name}
    charge.list_price = charge.hotel_service.price_on(charge.day, charge.age_group)
    _check_price(charge, previous, may_change_price)
    save_record(charge)


@transaction.atomic
def cancel_charge(charge: Charge, *, reason: str) -> None:
    charge = Charge.objects.select_for_update().get(pk=charge.pk)
    _check_open(charge)
    if not reason.strip():
        raise ValidationError({"reason": _("Enter the reason.")})
    charge.is_cancelled = True
    charge.cancellation_reason = reason.strip()
    save_record(charge)


# --------------------------------------------------------------------------
# Penalties
# --------------------------------------------------------------------------
def proposed_penalty(reserved: ReservedRoom, *, no_show: bool = False, on: date | None = None) -> Decimal:
    """By the rate plan. An inquiry was never confirmed and costs nothing."""
    if reserved.status != Status.CONFIRMED or reserved.price <= 0:
        return Decimal(0)
    plan = reserved.rate_plan
    on = on or timezone.localdate()
    late = no_show or not plan.is_refundable or (reserved.arrival - on).days < plan.free_cancellation_days
    if not late:
        return Decimal(0)
    if not plan.is_refundable or plan.late_penalty == LatePenalty.WHOLE_STAY:
        return reserved.price
    first = min(reserved.nights.all(), key=lambda night: night.day, default=None)
    return first.amount if first else Decimal(0)


def penalty_category() -> VatCategory:
    category = VatCategory.objects.filter(is_penalty=True).first()
    if category is None:
        raise ConflictError(
            _("Choose which VAT category is for penalties: Nomenclatures, VAT."), code="no_penalty_vat"
        )
    return category


def charge_penalty(
    reserved: ReservedRoom, *, no_show: bool, amount: Decimal | None = None, reason: str = ""
) -> Charge | None:
    """Before the room is dropped. ``amount`` None takes the proposed one."""
    proposed = proposed_penalty(reserved, no_show=no_show)
    if amount is None:
        amount = proposed
    if amount != proposed and not reason.strip():
        raise ValidationError({"penalty_reason": _("Enter the reason for the penalty.")})
    if amount <= 0:
        return None

    def describe() -> str:
        what = _("Penalty for a no-show") if no_show else _("Penalty for a cancellation")
        room = reserved.room_type.name_in(get_language())
        return f"{what}: {room}, {_day(reserved.arrival)} – {_day(reserved.departure)}"

    charge = Charge(
        reservation=reserved.reservation,
        reserved_room=reserved,
        kind=ChargeKind.PENALTY,
        day=timezone.localdate(),
        **in_every_language(describe),
        unit=Unit.PIECE,
        quantity=Decimal(1),
        unit_price=amount,
        list_price=proposed,
        price_reason=reason.strip() if amount != proposed else "",
        amount=amount,
        vat_category=penalty_category(),
    )
    save_record(charge)
    return charge


@transaction.atomic
def save_penalty(charge: Charge, *, may_change_price: bool = True) -> None:
    """Only the amount and its reason change."""
    previous = Charge.objects.select_for_update().get(pk=charge.pk)
    _check_open(previous)
    charge.quantity = Decimal(1)
    _check_price(charge, previous, may_change_price)
    save_record(charge)


def drop_penalties(reserved: ReservedRoom) -> None:
    """The cancellation is taken back, and so is its penalty."""
    for charge in reserved.charges.filter(kind=ChargeKind.PENALTY, is_cancelled=False):
        cancel_charge(charge, reason=_("The cancellation was taken back."))
