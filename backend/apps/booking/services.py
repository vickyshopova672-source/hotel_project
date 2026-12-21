"""What a visitor without an account may do: see what is free and ask for a room.

A request is an inquiry: it keeps the room for a few days and the reception confirms it. The limits
below stop somebody from blocking the hotel with invented requests; the number of requests from one
address is limited in the API.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.core.context import acting_as
from apps.core.exceptions import ConflictError
from apps.organizations.models import Property
from apps.parties.models import Client, ClientKind
from apps.parties.services import save_client
from apps.pricing.calculator import Offer, calculate_offers
from apps.reservations.availability import free_by_night
from apps.reservations.models import Reservation, ReservedRoom, Source, Status
from apps.reservations.services import create_reservation, lock_hotel

from .emails import tell_guest_received, tell_hotel
from .models import BookingPage

MAX_NIGHTS = 30
MAX_DAYS_AHEAD = 500
MAX_WAITING = 20
MAX_WAITING_PER_GUEST = 3


@dataclass
class Visitor:
    first_name: str
    last_name: str
    email: str
    phone: str
    notes: str = ""


def open_page(slug: str) -> BookingPage | None:
    pages = BookingPage.objects.select_related("property")
    return pages.filter(slug=slug, is_open=True, property__is_active=True, property__deleted_marker=0).first()


@transaction.atomic
def save_page(page: BookingPage, plans: list | None) -> None:
    """``plans`` None leaves them as they are."""
    if plans is None:
        plans = [] if page._state.adding else list(page.rate_plans.all())
    if any(plan.property_id != page.property_id for plan in plans):
        raise ValidationError({"rate_plans": _("The rate plan belongs to another hotel.")})
    if page.is_open and not any(plan.is_active and not plan.is_deleted for plan in plans):
        raise ValidationError({"rate_plans": _("Choose at least one rate plan to show.")})
    page.save()
    page.rate_plans.set(plans)


# --------------------------------------------------------------------------
# What is free
# --------------------------------------------------------------------------
def _check_dates(arrival, departure) -> None:
    today = timezone.localdate()
    if arrival < today:
        raise ValidationError({"arrival": _("The date is in the past.")})
    if arrival > today + timedelta(days=MAX_DAYS_AHEAD):
        raise ValidationError({"arrival": _("Reservations for this date are not accepted yet.")})
    if (departure - arrival).days > MAX_NIGHTS:
        raise ValidationError(
            {"departure": _("For more than %(days)s nights please contact the hotel.") % {"days": MAX_NIGHTS}}
        )


def find_offers(page: BookingPage, **stay) -> list[Offer]:
    """Only what can be booked now. How many rooms are left is not told."""
    _check_dates(stay["arrival"], stay["departure"])
    shown = set(page.rate_plans.values_list("pk", flat=True))
    offers = calculate_offers(page.property, **stay)
    free = free_by_night(page.property, stay["arrival"], stay["departure"])
    return [
        offer
        for offer in offers
        if not offer.problems and offer.rate_plan.pk in shown and min(free[offer.room_type.pk].values()) > 0
    ]


# --------------------------------------------------------------------------
# A request
# --------------------------------------------------------------------------
def _client(visitor: Visitor) -> tuple[Client, str]:
    """The client, and the phone if it is not the one we know.

    The same person as before if the name and the e-mail match. A known client is not changed:
    anybody may know the name and the e-mail of somebody else. The visitor is not told either.
    """
    known = Client.objects.filter(
        kind=ClientKind.PERSON,
        is_active=True,
        anonymized_at=None,
        email__iexact=visitor.email,
        first_name__iexact=visitor.first_name,
        last_name__iexact=visitor.last_name,
    ).first()
    if known:
        return known, visitor.phone if known.phone != visitor.phone else ""
    client = Client(
        kind=ClientKind.PERSON,
        first_name=visitor.first_name,
        last_name=visitor.last_name,
        email=visitor.email,
        phone=visitor.phone,
        language=get_language(),
    )
    save_client(client)
    return client, ""


def _check_waiting(hotel: Property, visitor: Visitor) -> None:
    waiting = Reservation.objects.filter(
        property=hotel,
        source=Source.WEBSITE,
        hold_until__gte=timezone.localdate(),
        rooms__status=Status.INQUIRY,
    ).distinct()
    if (
        waiting.count() >= MAX_WAITING
        or waiting.filter(client__email__iexact=visitor.email).count() >= MAX_WAITING_PER_GUEST
    ):
        raise ConflictError(
            _("There are too many unanswered requests. Please contact the hotel."), code="too_many_requests"
        )


def _notes(visitor: Visitor, other_phone: str) -> str:
    lines = [visitor.notes.strip(), _("Phone: %(phone)s") % {"phone": other_phone} if other_phone else ""]
    return "\n".join(filter(None, lines))


@transaction.atomic
def request_room(
    page: BookingPage, room: ReservedRoom, visitor: Visitor, *, expected_total: Decimal
) -> Reservation:
    """``expected_total`` is what the visitor has seen: a price changed meanwhile is not agreed silently."""
    _check_dates(room.arrival, room.departure)
    if not page.rate_plans.filter(pk=room.rate_plan_id).exists():
        raise ValidationError({"rate_plan": _("It is not active.")})
    hotel = page.property
    lock_hotel(hotel.pk)
    _check_waiting(hotel, visitor)
    # Not on behalf of the employee who may be logged in on the same computer.
    with acting_as(None):
        client, other_phone = _client(visitor)
        reservation = Reservation(
            property=hotel,
            client=client,
            source=Source.WEBSITE,
            hold_until=min(timezone.localdate() + timedelta(days=page.hold_days), room.arrival),
            notes=_notes(visitor, other_phone),
        )
        create_reservation(reservation, [room], confirmed=False)
    if room.price != expected_total:
        raise ConflictError(_("The price has just changed. Search again."), code="price_changed")
    transaction.on_commit(lambda: tell_guest_received(reservation))
    transaction.on_commit(lambda: tell_hotel(reservation, page.notify_email))
    return reservation
