"""Reservations.

    Property --< Reservation >-- Client       who reserves; the payer may be another client
    Reservation --< ReservedRoom              a room type for some dates; the room itself is chosen later
    ReservedRoom --< ReservedNight            the agreed price of every night
    Reservation --< Payment                   what has been paid and returned

The status belongs to the reserved room, because the rooms of one reservation may have different
dates. The agreed prices are stored: later changes of the price list do not affect them.
"""

from builtins import property as computed  # ``property`` is a field of Reservation
from datetime import date
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext as _now
from django.utils.translation import gettext_lazy as _

from apps.core.exceptions import ConflictError
from apps.core.models import (
    ALIVE,
    AliveManager,
    AllObjectsManager,
    BaseModel,
    SoftDeleteQuerySet,
    unique_alive,
)
from apps.nomenclatures.models import PaymentMethod
from apps.organizations.models import Property
from apps.parties.models import Client
from apps.pricing.models import CENT, PriceField, RatePlan
from apps.rooms.models import Room, RoomType


class Status(models.TextChoices):
    INQUIRY = "inquiry", _("Inquiry")
    CONFIRMED = "confirmed", _("Confirmed")
    CHECKED_IN = "checked_in", _("Checked in")
    CHECKED_OUT = "checked_out", _("Checked out")
    CANCELLED = "cancelled", _("Cancelled")
    NO_SHOW = "no_show", _("No-show")


OPEN = (Status.INQUIRY, Status.CONFIRMED)
DROPPED = (Status.CANCELLED, Status.NO_SHOW)


class Source(models.TextChoices):
    PHONE = "phone", _("Phone")
    EMAIL = "email", _("E-mail")
    WALK_IN = "walk_in", _("At the reception")
    WEBSITE = "website", _("Website")
    AGENCY = "agency", _("Agency")
    BOOKING = "booking", _("Booking.com")
    OTHER = "other", _("Other")


class Reservation(BaseModel):
    # The rooms are part of it. Payments are not: a reservation with payments is not deleted.
    soft_delete_ignored_relations = ("rooms",)

    property = models.ForeignKey(Property, models.PROTECT, related_name="reservations")
    number = models.PositiveIntegerField(_("number"), editable=False)
    client = models.ForeignKey(Client, models.PROTECT, verbose_name=_("client"), related_name="reservations")
    payer = models.ForeignKey(
        Client,
        models.PROTECT,
        verbose_name=_("payer"),
        related_name="paid_reservations",
        null=True,
        blank=True,
    )
    source = models.CharField(_("source"), max_length=20, choices=Source.choices, default=Source.PHONE)
    external_reference = models.CharField(_("number at the agency"), max_length=50, blank=True)
    # The last day on which an inquiry still keeps its rooms.
    hold_until = models.DateField(_("kept until"), null=True, blank=True)
    deposit_amount = PriceField(_("deposit"), default=0, validators=[MinValueValidator(0)])
    deposit_due = models.DateField(_("deposit due"), null=True, blank=True)
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        verbose_name = _("reservation")
        verbose_name_plural = _("reservations")
        ordering = ["-number"]
        constraints = [
            unique_alive("property", "number", name="reservations_number_unique_alive"),
            models.CheckConstraint(condition=Q(deposit_amount__gte=0), name="reservations_deposit"),
        ]

    def __str__(self) -> str:
        return str(self.number)

    def check_can_soft_delete(self) -> None:
        if self.rooms.filter(status__in=(Status.CHECKED_IN, Status.CHECKED_OUT)).exists():
            raise ConflictError(_now("Guests have been checked in. The reservation cannot be deleted."))

    # Summed in Python: there are few rooms and lists prefetch them.
    @computed
    def is_expired(self) -> bool:
        return self.hold_until is not None and self.hold_until < timezone.localdate()

    @computed
    def status(self) -> str:
        """One status for all rooms: of the guests in the house, else of what is still expected."""
        statuses = {room.status for room in self.rooms.all()}
        order = (
            Status.CHECKED_IN,
            Status.INQUIRY,
            Status.CONFIRMED,
            Status.CHECKED_OUT,
            Status.NO_SHOW,
        )
        return next((status for status in order if status in statuses), Status.CANCELLED)

    @computed
    def _expected(self) -> list["ReservedRoom"]:
        return [room for room in self.rooms.all() if room.status not in DROPPED]

    @computed
    def arrival(self) -> date | None:
        rooms = self._expected or self.rooms.all()
        return min((room.arrival for room in rooms), default=None)

    @computed
    def departure(self) -> date | None:
        rooms = self._expected or self.rooms.all()
        return max((room.departure for room in rooms), default=None)

    @computed
    def total(self) -> Decimal:
        return sum((room.price for room in self._expected), Decimal(0))

    @computed
    def paid(self) -> Decimal:
        return sum((payment.signed_amount for payment in self.payments.all()), Decimal(0))

    @computed
    def balance(self) -> Decimal:
        return self.total - self.paid


class ReservedRoomQuerySet(SoftDeleteQuerySet):
    def keeping_rooms(self) -> "ReservedRoomQuerySet":
        """Those that take a room. An inquiry stops by itself after the last day of its term."""
        return self.alive().filter(
            Q(status__in=(Status.CONFIRMED, Status.CHECKED_IN, Status.CHECKED_OUT))
            | Q(status=Status.INQUIRY, reservation__hold_until__gte=timezone.localdate()),
            reservation__deleted_marker=ALIVE,
        )

    def in_period(self, start: date, end: date) -> "ReservedRoomQuerySet":
        """With at least one night from ``start`` to the night before ``end``."""
        return self.filter(arrival__lt=end, departure__gt=start)


class AliveReservedRooms(AliveManager.from_queryset(ReservedRoomQuerySet)):
    pass


class AllReservedRooms(AllObjectsManager.from_queryset(ReservedRoomQuerySet)):
    pass


class ReservedRoom(BaseModel):
    soft_delete_ignored_relations = ("nights",)
    part_of = "reservation"

    reservation = models.ForeignKey(
        Reservation, models.PROTECT, verbose_name=_("reservation"), related_name="rooms"
    )
    room_type = models.ForeignKey(
        RoomType, models.PROTECT, verbose_name=_("room type"), related_name="reserved_rooms"
    )
    rate_plan = models.ForeignKey(
        RatePlan, models.PROTECT, verbose_name=_("rate plan"), related_name="reserved_rooms"
    )
    room = models.ForeignKey(
        Room, models.PROTECT, verbose_name=_("room"), related_name="reserved_rooms", null=True, blank=True
    )
    arrival = models.DateField(_("arrival"))
    departure = models.DateField(_("departure"))
    adults = models.PositiveSmallIntegerField(_("adults"), validators=[MinValueValidator(1)])
    children_ages = models.JSONField(_("ages of the children"), default=list, blank=True)
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.CONFIRMED)
    cancellation_reason = models.CharField(_("reason for the cancellation"), max_length=200, blank=True)
    # For the whole stay. Always the sum of the nights.
    price = PriceField(_("price"), default=0, editable=False)
    manual_price = PriceField(_("agreed price"), null=True, blank=True, validators=[MinValueValidator(0)])
    manual_price_reason = models.CharField(_("reason for the agreed price"), max_length=200, blank=True)

    objects = AliveReservedRooms()
    all_objects = AllReservedRooms()

    class Meta:
        verbose_name = _("reserved room")
        verbose_name_plural = _("reserved rooms")
        ordering = ["arrival", "id"]
        indexes = [models.Index(fields=["arrival", "departure"], name="reservations_room_period")]
        constraints = [
            models.CheckConstraint(condition=Q(departure__gt=F("arrival")), name="reservations_room_dates"),
            models.CheckConstraint(
                condition=Q(manual_price__isnull=True) | Q(manual_price__gte=0),
                name="reservations_room_manual_price",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.room_type}, {self.arrival} - {self.departure}"

    @property
    def calculated_price(self) -> Decimal | None:
        """By the price list; None if it had no price for some of the nights."""
        prices = [night.calculated for night in self.nights.all()]
        return None if None in prices else sum(prices, Decimal(0))


class ReservedNight(models.Model):
    """Not a ``BaseModel``: rewritten with the reserved room, whose history shows the price."""

    reserved_room = models.ForeignKey(ReservedRoom, models.CASCADE, related_name="nights")
    day = models.DateField(_("night of"))
    calculated = PriceField(_("by the price list"), null=True)
    amount = PriceField(_("agreed"))

    class Meta:
        verbose_name = _("reserved night")
        verbose_name_plural = _("reserved nights")
        ordering = ["day"]
        constraints = [
            models.UniqueConstraint(fields=["reserved_room", "day"], name="reservations_night_unique")
        ]

    def __str__(self) -> str:
        return f"{self.day}: {self.amount}"


class Payment(BaseModel):
    """Only a note that money was received. Invoices and receipts are a separate module."""

    reservation = models.ForeignKey(
        Reservation, models.PROTECT, verbose_name=_("reservation"), related_name="payments"
    )
    paid_on = models.DateField(_("date"))
    amount = PriceField(_("amount"), validators=[MinValueValidator(CENT)])
    is_refund = models.BooleanField(_("returned to the client"), default=False)
    method = models.ForeignKey(
        PaymentMethod, models.PROTECT, verbose_name=_("payment method"), related_name="payments"
    )
    notes = models.CharField(_("notes"), max_length=200, blank=True)

    class Meta:
        verbose_name = _("payment")
        verbose_name_plural = _("payments")
        ordering = ["-paid_on", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="reservations_payment_positive")
        ]

    def __str__(self) -> str:
        return str(self.signed_amount)

    @property
    def signed_amount(self) -> Decimal:
        return -self.amount if self.is_refund else self.amount
