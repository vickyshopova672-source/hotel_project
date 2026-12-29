"""Reservations.

    Property --< Reservation >-- Client       who reserves; the payer may be another client
    Reservation --< ReservedRoom              a room type for some dates; the room itself is chosen later
    ReservedRoom --< ReservedNight            the agreed price of every night
    ReservedRoom --< Guest                    who stays there: the register of guests
    ReservedRoom --< RoomStay                 in which room, when the guests are moved
    Reservation --< Payment                   what has been paid and returned
    Reservation --< Charge                    services and penalties, besides the nights

The status belongs to the reserved room, because the rooms of one reservation may have different
dates. The agreed prices are stored: later changes of the price list do not affect them.
"""

from builtins import property as computed  # ``property`` is a field of Reservation
from datetime import date, timedelta
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext as _now
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import HotelService, Unit
from apps.core.encryption import EncryptedTextField, mask
from apps.core.exceptions import ConflictError
from apps.core.models import (
    ALIVE,
    AliveManager,
    AllObjectsManager,
    BaseModel,
    SoftDeleteQuerySet,
    unique_alive,
)
from apps.nomenclatures.models import AgeGroup, PaymentMethod, VatCategory, country_code
from apps.organizations.models import Company, Property
from apps.parties.models import Client
from apps.pricing.models import CENT, PaymentPolicy, PriceField, RatePlan
from apps.rooms.models import Room, RoomType


class Status(models.TextChoices):
    INQUIRY = "inquiry", _("Inquiry")
    CONFIRMED = "confirmed", _("Confirmed")
    CHECKED_IN = "checked_in", _("Checked in")
    CHECKED_OUT = "checked_out", _("Checked out")
    CANCELLED = "cancelled", _("Cancelled")
    NO_SHOW = "no_show", _("No-show")


OPEN = (Status.INQUIRY, Status.CONFIRMED)
HOSTED = (Status.CHECKED_IN, Status.CHECKED_OUT)
DROPPED = (Status.CANCELLED, Status.NO_SHOW)

# Who comes before this hour has slept here the previous night.
NIGHT_ENDS = timedelta(hours=6)


class Source(models.TextChoices):
    PHONE = "phone", _("Phone")
    EMAIL = "email", _("E-mail")
    WALK_IN = "walk_in", _("At the reception")
    WEBSITE = "website", _("Website")
    AGENCY = "agency", _("Agency")
    BOOKING = "booking", _("Booking.com")
    OTHER = "other", _("Other")


class Reservation(BaseModel):
    # The rooms and the charges are part of it. Payments are not: a reservation with payments is not deleted.
    soft_delete_ignored_relations = ("rooms", "charges")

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
    # The last day on which the rooms are kept. For an inquiry somebody chooses it; for a confirmed
    # reservation it is the term of an unpaid deposit, see ``services.update_deposit``.
    hold_until = models.DateField(_("kept until"), null=True, blank=True)
    deposit_amount = PriceField(_("deposit"), default=0, validators=[MinValueValidator(0)])
    deposit_due = models.DateField(_("deposit due"), null=True, blank=True)
    # The deposit follows the policies of the rooms, unless something else was agreed with the client.
    deposit_manual = models.BooleanField(_("another deposit was agreed"), default=False)
    deposit_reason = models.CharField(_("reason for the other deposit"), max_length=200, blank=True)
    release_unpaid = models.BooleanField(_("given up if the deposit is not paid in time"), default=False)
    # When the rest of the price is due; empty: on arrival. Only for reminding.
    rest_due = models.DateField(_("the rest is due"), null=True, blank=True, editable=False)
    # From this day the term for the deposit is counted.
    confirmed_on = models.DateField(_("confirmed on"), null=True, blank=True, editable=False)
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
        """The rooms are free again: an inquiry without an answer, or a deposit that was not paid."""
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
        return sum((room.price for room in self._expected), Decimal(0)) + self.charged

    @computed
    def charged(self) -> Decimal:
        """Services and penalties."""
        return sum((charge.amount for charge in self.charges.all() if not charge.is_cancelled), Decimal(0))

    @computed
    def paid(self) -> Decimal:
        return sum((payment.signed_amount for payment in self.payments.all()), Decimal(0))

    @computed
    def balance(self) -> Decimal:
        return self.total - self.paid


def not_released(prefix: str = "") -> Q:
    """Leaves out the confirmed rooms that were given up because the deposit was not paid in time.

    ``prefix`` leads to the reserved room. The day decides it, so no job has to run at midnight.
    """
    hold_until = f"{prefix}reservation__hold_until"
    return (
        ~Q(**{f"{prefix}status": Status.CONFIRMED})
        | Q(**{f"{hold_until}__isnull": True})
        | Q(**{f"{hold_until}__gte": timezone.localdate()})
    )


class ReservedRoomQuerySet(SoftDeleteQuerySet):
    def keeping_rooms(self) -> "ReservedRoomQuerySet":
        """Those that take a room. After the last day of its term a reservation stops by itself."""
        return self.alive().filter(
            not_released(),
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
    soft_delete_ignored_relations = ("nights", "guests", "room_stays", "charges")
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
    # That of the plan, or another one with a reason. What counts are the terms: a copy from the
    # day on which they were agreed.
    policy = models.ForeignKey(
        PaymentPolicy,
        models.PROTECT,
        verbose_name=_("payment and cancellation policy"),
        related_name="+",
        null=True,
        blank=True,
    )
    policy_reason = models.CharField(_("reason for the other policy"), max_length=200, blank=True)
    terms = models.JSONField(_("agreed terms"), default=dict, editable=False)
    room = models.ForeignKey(
        Room, models.PROTECT, verbose_name=_("room"), related_name="reserved_rooms", null=True, blank=True
    )
    arrival = models.DateField(_("arrival"))
    departure = models.DateField(_("departure"))
    adults = models.PositiveSmallIntegerField(_("adults"), validators=[MinValueValidator(1)])
    children_ages = models.JSONField(_("ages of the children"), default=list, blank=True)
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.CONFIRMED)
    cancellation_reason = models.CharField(_("reason for the cancellation"), max_length=200, blank=True)
    checked_in_at = models.DateTimeField(_("checked in at"), null=True, blank=True, editable=False)
    checked_out_at = models.DateTimeField(_("checked out at"), null=True, blank=True, editable=False)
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

    @property
    def night_amounts(self) -> list[Decimal]:
        return [night.amount for night in sorted(self.nights.all(), key=lambda night: night.day)]

    @property
    def expected_guests(self) -> int:
        return self.adults + len(self.children_ages)

    @property
    def guest_count(self) -> int:
        return len(self.guests.all())

    @property
    def present_count(self) -> int:
        return sum(1 for guest in self.guests.all() if guest.arrived_at and not guest.left_at)

    def guests_on(self, night: date) -> "list[Guest] | None":
        """Who slept here that night, for the tourist tax and the meals.

        None if it is not known yet: before the check-in, and from tonight on, when more may come.
        """
        if self.status not in HOSTED:
            return None
        if self.status == Status.CHECKED_IN and night >= timezone.localdate():
            return None
        return [guest for guest in self.guests.all() if guest.slept_on(night)]

    def persons_on(self, night: date) -> int:
        guests = self.guests_on(night)
        return self.expected_guests if guests is None else len(guests)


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


class ChargeKind(models.TextChoices):
    SERVICE = "service", _("Service")
    PENALTY = "penalty", _("Penalty")


class Charge(BaseModel):
    """Paid besides the nights: a service, or a penalty for a cancellation or a no-show.

    Never deleted: cancelled with a reason, and only while it is in no invoice.
    """

    part_of = "reservation"

    reservation = models.ForeignKey(
        Reservation, models.PROTECT, verbose_name=_("reservation"), related_name="charges"
    )
    reserved_room = models.ForeignKey(
        ReservedRoom, models.PROTECT, verbose_name=_("room"), related_name="charges", null=True, blank=True
    )
    kind = models.CharField(_("kind"), max_length=20, choices=ChargeKind.choices, default=ChargeKind.SERVICE)
    hotel_service = models.ForeignKey(
        HotelService, models.PROTECT, verbose_name=_("service"), related_name="charges", null=True, blank=True
    )
    age_group = models.ForeignKey(
        AgeGroup, models.PROTECT, verbose_name=_("age group"), related_name="charges", null=True, blank=True
    )
    # Who sells it: the company of the outlet. None: the one that runs the accommodation.
    company = models.ForeignKey(
        Company, models.PROTECT, verbose_name=_("company"), related_name="charges", null=True, blank=True
    )
    day = models.DateField(_("date"))
    description = models.CharField(_("description"), max_length=300)
    translations = models.JSONField(_("description in other languages"), default=dict, blank=True)
    unit = models.CharField(_("unit"), max_length=20, choices=Unit.choices, default=Unit.PIECE)
    quantity = models.DecimalField(
        _("quantity"), max_digits=10, decimal_places=2, default=1, validators=[MinValueValidator(CENT)]
    )
    unit_price = PriceField(_("unit price with VAT"), validators=[MinValueValidator(0)])
    # By the price list, or the proposed penalty; None if there is no price.
    list_price = PriceField(_("by the price list"), null=True, editable=False)
    price_reason = models.CharField(_("reason for the price"), max_length=200, blank=True)
    amount = PriceField(_("amount"), editable=False)
    vat_category = models.ForeignKey(
        VatCategory, models.PROTECT, verbose_name=_("VAT category"), related_name="charges"
    )
    is_cancelled = models.BooleanField(_("cancelled"), default=False, editable=False)
    cancellation_reason = models.CharField(_("reason for the cancellation"), max_length=200, blank=True)

    class Meta:
        verbose_name = _("charge")
        verbose_name_plural = _("charges")
        ordering = ["day", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="reservations_charge_quantity"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="reservations_charge_price"),
        ]

    def __str__(self) -> str:
        return self.description

    def description_in(self, language: str) -> str:
        return self.translations.get(language) or self.description


# --------------------------------------------------------------------------
# Guests
# --------------------------------------------------------------------------
class Sex(models.TextChoices):
    MALE = "M", _("Male")
    FEMALE = "F", _("Female")


class DocumentType(models.TextChoices):
    """The codes of ESTI, the state register of tourists."""

    ID_CARD = "ICA", _("Identity card")
    PASSPORT = "PAS", _("Passport")
    DRIVING_LICENCE = "DRL", _("Driving licence")


class GuestQuerySet(SoftDeleteQuerySet):
    def incomplete(self) -> "GuestQuerySet":
        """The same rule as ``Guest.missing``."""
        return self.filter(
            Q(document_type="")
            | Q(document_number_index="")
            | Q(document_issued_on=None)
            | Q(document_country="")
            | Q(citizenship="BG", personal_number_index="")
        )


class AliveGuests(AliveManager.from_queryset(GuestQuerySet)):
    pass


class AllGuests(AllObjectsManager.from_queryset(GuestQuerySet)):
    pass


class Guest(BaseModel):
    """A person in a reserved room, with the data required by art. 116 of the Tourism Act.

    The data is copied for every stay: the register must show it as it was then. The numbers are
    encrypted; the ``_index`` columns allow only an exact search (see ``apps.core.encryption``).
    """

    reserved_room = models.ForeignKey(
        ReservedRoom, models.PROTECT, verbose_name=_("reserved room"), related_name="guests"
    )
    # Only if the guest is also a client, e.g. the one who made the reservation.
    client = models.ForeignKey(
        Client, models.PROTECT, verbose_name=_("client"), related_name="stays", null=True, blank=True
    )
    first_name = models.CharField(_("first name"), max_length=100)
    middle_name = models.CharField(_("middle name"), max_length=100, blank=True)
    last_name = models.CharField(_("last name"), max_length=100)
    birth_date = models.DateField(_("birth date"), null=True)
    sex = models.CharField(_("sex"), max_length=1, choices=Sex.choices)
    citizenship = models.CharField(_("citizenship"), max_length=2, validators=[country_code])

    personal_number = EncryptedTextField(_("personal number"), blank=True)
    personal_number_index = models.CharField(max_length=64, blank=True, editable=False, db_index=True)
    document_type = models.CharField(_("document"), max_length=3, choices=DocumentType.choices, blank=True)
    document_number = EncryptedTextField(_("document number"), blank=True)
    document_number_index = models.CharField(max_length=64, blank=True, editable=False, db_index=True)
    document_issued_on = models.DateField(_("issued on"), null=True, blank=True)
    document_country = models.CharField(_("issued by"), max_length=2, blank=True, validators=[country_code])
    arrived_at = models.DateTimeField(_("arrived at"), null=True, blank=True, editable=False)
    left_at = models.DateTimeField(_("left at"), null=True, blank=True, editable=False)

    objects = AliveGuests()
    all_objects = AllGuests()

    class Meta:
        verbose_name = _("guest")
        verbose_name_plural = _("guests")
        ordering = ["id"]

    def __str__(self) -> str:
        return self.full_name

    @property
    def full_name(self) -> str:
        names = " ".join(filter(None, [self.first_name, self.middle_name, self.last_name]))
        return names or _now("Anonymized guest")

    def slept_on(self, night: date) -> bool:
        """Everyone who came stays for at least one night, as the reservation does."""
        if self.arrived_at is None:
            return False
        first = timezone.localdate(self.arrived_at - NIGHT_ENDS)
        if self.left_at is None:
            return first <= night
        came, left = timezone.localdate(self.arrived_at), timezone.localdate(self.left_at)
        return first <= night < max(left, came + timedelta(days=1))

    @property
    def personal_number_masked(self) -> str:
        return mask(self.personal_number)

    @property
    def document_number_masked(self) -> str:
        return mask(self.document_number)

    @property
    def missing(self) -> list[str]:
        """What the register requires and is not entered yet."""
        required = ["document_type", "document_number", "document_issued_on", "document_country"]
        if self.citizenship == "BG":
            required.insert(0, "personal_number")
        return [field for field in required if not getattr(self, field)]


class RoomStay(models.Model):
    """The guests of ``reserved_room`` were in ``room`` from ... until ... (empty = still there)."""

    reserved_room = models.ForeignKey(ReservedRoom, models.CASCADE, related_name="room_stays")
    room = models.ForeignKey(Room, models.PROTECT, verbose_name=_("room"), related_name="room_stays")
    start = models.DateTimeField(_("from"))
    end = models.DateTimeField(_("until"), null=True, blank=True)

    class Meta:
        verbose_name = _("stay in a room")
        verbose_name_plural = _("stays in rooms")
        ordering = ["start", "id"]

    def __str__(self) -> str:
        return f"{self.room}: {self.start} - {self.end or ''}"
