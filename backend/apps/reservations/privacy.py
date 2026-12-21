"""Personal data in the reservations: see ``apps.parties.privacy``."""

from datetime import date

from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils.translation import gettext as _

from apps.core.dates import start_of
from apps.core.exceptions import ConflictError
from apps.parties.models import Client

from .models import OPEN, Guest, Payment, Reservation, ReservedRoom, Status


def _reservations(client: Client):
    return Reservation.all_objects.filter(Q(client=client) | Q(payer=client))


class ReservationData:
    name = "reservations"

    def check_can_erase(self, client: Client) -> None:
        unfinished = ReservedRoom.objects.filter(
            status__in=(*OPEN, Status.CHECKED_IN), reservation__in=_reservations(client).alive()
        )
        if unfinished.exists():
            raise ConflictError(
                _("The client has an unfinished reservation. Finish or cancel it first."),
                code="client_has_reservations",
            )

    def used_since(self, since: date) -> list[QuerySet]:
        recent = Reservation.all_objects.filter(
            Q(created_at__gte=start_of(since))
            | Exists(ReservedRoom.all_objects.filter(reservation=OuterRef("pk"), departure__gte=since))
        )
        stays = Guest.all_objects.filter(reserved_room__departure__gte=since, client__isnull=False)
        return [
            recent.values("client"),
            recent.filter(payer__isnull=False).values("payer"),  # NULL would exclude everybody
            stays.values("client"),
        ]

    def erase(self, client: Client) -> None:
        """The reservations stay for the reports; only the free text may identify the person."""
        ids = list(_reservations(client).values_list("pk", flat=True))
        rooms = ReservedRoom.all_objects.filter(reservation__in=ids)
        payments = Payment.all_objects.filter(reservation__in=ids)
        room_texts = {"cancellation_reason": "", "manual_price_reason": ""}
        ReservedRoom.history.filter(id__in=list(rooms.values_list("pk", flat=True))).update(**room_texts)
        Payment.history.filter(id__in=list(payments.values_list("pk", flat=True))).update(notes="")
        Reservation.history.filter(id__in=ids).update(notes="", external_reference="")
        rooms.update(**room_texts)
        payments.update(notes="")
        Reservation.all_objects.filter(pk__in=ids).update(notes="", external_reference="")
        # The register of guests is required by law (Tourism Act, art. 116), so it is only separated
        # from the client. GDPR art. 17 (3) (b).
        Guest.history.filter(client=client).update(client=None)
        Guest.all_objects.filter(client=client).update(client=None)

    def export(self, client: Client) -> list[dict]:
        records = _reservations(client).select_related("property").prefetch_related("rooms", "payments")
        stays = [
            {
                "hotel": guest.reserved_room.reservation.property.name,
                "name": guest.full_name,
                "personal_number": guest.personal_number,
                "document_type": guest.document_type,
                "document_number": guest.document_number,
                "arrived_at": guest.arrived_at and guest.arrived_at.isoformat(),
                "left_at": guest.left_at and guest.left_at.isoformat(),
            }
            for guest in Guest.all_objects.filter(client=client).select_related(
                "reserved_room__reservation__property"
            )
        ]
        return stays + [
            {
                "hotel": record.property.name,
                "number": record.number,
                "created_at": record.created_at.isoformat(),
                "notes": record.notes,
                "rooms": [
                    {
                        "arrival": room.arrival.isoformat(),
                        "departure": room.departure.isoformat(),
                        "adults": room.adults,
                        "children_ages": room.children_ages,
                        "status": room.status,
                        "price": str(room.price),
                    }
                    for room in record.rooms.all()
                ],
                "payments": [
                    {"date": payment.paid_on.isoformat(), "amount": str(payment.signed_amount)}
                    for payment in record.payments.all()
                ],
            }
            for record in records
        ]
