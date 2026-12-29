"""E-mails about the requests from the booking page.

What the visitor typed is never in them: otherwise the page could be used to send texts to strangers.
A mail server that does not answer must not spoil the request, so errors are only logged.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils.formats import date_format
from django.utils.translation import get_language, override
from django.utils.translation import gettext as _

from apps.reservations.folio import deposit_text, room_conditions
from apps.reservations.models import Reservation, Source

logger = logging.getLogger(__name__)


def _send(subject: str, lines: list[str], to: str, reply_to: str = "") -> None:
    message = EmailMessage(subject, "\n".join(lines), to=[to], reply_to=[reply_to] if reply_to else None)
    try:
        message.send()
    except Exception:  # whatever the mail server or the network does
        logger.exception("An e-mail about a reservation from the booking page was not sent.")


def _day(value) -> str:
    return date_format(value, "SHORT_DATE_FORMAT")


def _stay(reservation: Reservation) -> list[str]:
    language = get_language()
    return [
        f"{room.room_type.name_in(language)}, {room.rate_plan.name_in(language)}: "
        f"{_day(room.arrival)} – {_day(room.departure)}, {room.price} EUR"
        for room in reservation.rooms.select_related("room_type", "rate_plan")
    ]


def _conditions(reservation: Reservation) -> list[str]:
    """What the client was shown on the page, with the dates and amounts that are agreed now."""
    rooms = list(reservation.rooms.select_related("room_type").prefetch_related("nights"))
    lines = [deposit_text(reservation)]
    for room in rooms:
        name = f"{room.room_type.name_in(get_language())}: " if len(rooms) > 1 else ""
        lines += [f"{name}{line}" for line in room_conditions(room)]
    return list(filter(None, lines))


def _tell_guest(reservation: Reservation, subject: str, *text: str) -> None:
    hotel = reservation.property
    contacts = filter(None, [hotel.name, hotel.address, hotel.city, hotel.phone, hotel.email])
    agreed = [_("Payment and cancellation:"), *_conditions(reservation)]
    lines = [*text, "", *_stay(reservation), "", *agreed, "", *contacts]
    _send(subject, lines, reservation.client.email, hotel.email)


def tell_guest_received(reservation: Reservation) -> None:
    with override(reservation.client.language):
        _tell_guest(
            reservation,
            _("Request No. %(number)s, %(hotel)s")
            % {"number": reservation.number, "hotel": reservation.property.name},
            _("We have received your request. This is not a confirmed reservation yet."),
            _("The room is kept for you until %(day)s. We will answer by then.")
            % {"day": _day(reservation.hold_until)},
        )


def tell_hotel(reservation: Reservation, to: str) -> None:
    if not to:
        return
    with override(settings.LANGUAGE_CODE):  # the main language, not that of the visitor
        subject = _("New request No. %(number)s from the website") % {"number": reservation.number}
        text = _("Answer until %(day)s: after that the room is free again.") % {
            "day": _day(reservation.hold_until)
        }
        _send(subject, [text, "", *_stay(reservation)], to)


def tell_guest_confirmed(reservation: Reservation) -> None:
    """Only about requests from the page: nobody of the staff created them."""
    if reservation.source != Source.WEBSITE or reservation.created_by_id or not reservation.client.email:
        return

    def send() -> None:
        # Read again: the one that was confirmed may still have its rooms as they were before.
        confirmed = Reservation.objects.select_related("property", "client").get(pk=reservation.pk)
        has_term = confirmed.deposit_due is not None and confirmed.deposit_due < confirmed.arrival
        with override(reservation.client.language):
            _tell_guest(
                confirmed,
                _("Confirmed reservation No. %(number)s, %(hotel)s")
                % {"number": reservation.number, "hotel": reservation.property.name},
                _("Your reservation is confirmed. We are expecting you!"),
                *([_("Please contact us about the ways to pay in advance.")] if has_term else []),
            )

    transaction.on_commit(send)
