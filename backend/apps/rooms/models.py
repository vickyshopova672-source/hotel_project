"""Rooms of the hotels.

    Property --< RoomType --< Room --< RoomOutage     when the room cannot be sold
    RoomType >--< Amenity                             what every room of the type has
    Room >--< Amenity                                 what this room has in addition

Prices are not here: they depend on the type, the dates and the guests.
(``property`` hides the builtin in these classes, as in ``apps.organizations.models``.)
"""

import re

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import AliveManager, AllObjectsManager, BaseModel, SoftDeleteQuerySet, unique_alive
from apps.nomenclatures.models import Amenity, Nomenclature
from apps.organizations.models import Building, Property

NUMBER_LENGTH = 10
MAX_GUESTS = 50
MIN_FLOOR, MAX_FLOOR = -5, 100


def natural_key(number: str) -> str:
    """Sorts "9" before "10" and "2A" before "10A" on every database."""
    return re.sub(r"\d+", lambda digits: digits.group().zfill(NUMBER_LENGTH), number.lower())


class RoomType(Nomenclature):
    _history_m2m_fields = ["amenities"]
    # The prices (apps.pricing) are of no use without the type and come back with it.
    soft_delete_ignored_relations = (
        "daily_rates",
        "rate_changes",
        "occupancy_discounts",
        "extra_person_charges",
        "child_discounts",
    )

    property = models.ForeignKey(Property, models.PROTECT, related_name="room_types")
    code = models.CharField(_("code"), max_length=10)
    description = models.TextField(_("description"), blank=True)
    # For how many people the price of the room is meant.
    standard_occupancy = models.PositiveSmallIntegerField(
        _("standard occupancy"), validators=[MinValueValidator(1), MaxValueValidator(MAX_GUESTS)]
    )
    max_adults = models.PositiveSmallIntegerField(
        _("most adults"), validators=[MinValueValidator(1), MaxValueValidator(MAX_GUESTS)]
    )
    max_children = models.PositiveSmallIntegerField(
        _("most children"), default=0, validators=[MaxValueValidator(MAX_GUESTS)]
    )
    max_occupancy = models.PositiveSmallIntegerField(
        _("most guests"), validators=[MinValueValidator(1), MaxValueValidator(MAX_GUESTS)]
    )
    amenities = models.ManyToManyField(
        Amenity, verbose_name=_("amenities"), related_name="room_types", blank=True
    )

    class Meta:
        verbose_name = _("room type")
        verbose_name_plural = _("room types")
        ordering = ["name"]
        constraints = [
            unique_alive("property", "code", name="rooms_type_code_unique_alive"),
            unique_alive("property", "name", name="rooms_type_name_unique_alive"),
            models.CheckConstraint(
                condition=Q(
                    standard_occupancy__gte=1,
                    standard_occupancy__lte=F("max_occupancy"),
                    max_adults__lte=F("max_occupancy"),
                    max_occupancy__lte=F("max_adults") + F("max_children"),
                ),
                name="rooms_type_occupancy",
            ),
        ]


class RoomQuerySet(SoftDeleteQuerySet):
    def with_state(self) -> "RoomQuerySet":
        """Adds ``out_today``, so that lists do not query the outages room by room."""
        return self.annotate(
            out_today=Exists(RoomOutage.objects.on(timezone.localdate()).filter(room=OuterRef("pk")))
        )


class AliveRooms(AliveManager.from_queryset(RoomQuerySet)):
    pass


class AllRooms(AllObjectsManager.from_queryset(RoomQuerySet)):
    pass


class Room(BaseModel):
    _history_m2m_fields = ["amenities"]
    # The outages are part of the room.
    soft_delete_ignored_relations = ("outages",)

    property = models.ForeignKey(Property, models.PROTECT, related_name="rooms")
    building = models.ForeignKey(
        Building, models.PROTECT, verbose_name=_("building"), related_name="rooms", null=True, blank=True
    )
    room_type = models.ForeignKey(RoomType, models.PROTECT, verbose_name=_("room type"), related_name="rooms")
    number = models.CharField(_("number"), max_length=NUMBER_LENGTH)
    number_key = models.CharField(max_length=100, editable=False)
    floor = models.SmallIntegerField(
        _("floor"), validators=[MinValueValidator(MIN_FLOOR), MaxValueValidator(MAX_FLOOR)]
    )
    amenities = models.ManyToManyField(
        Amenity, verbose_name=_("additional amenities"), related_name="rooms", blank=True
    )
    is_active = models.BooleanField(_("active"), default=True)
    notes = models.TextField(_("notes"), blank=True)

    objects = AliveRooms()
    all_objects = AllRooms()

    class Meta:
        verbose_name = _("room")
        verbose_name_plural = _("rooms")
        ordering = ["floor", "number_key"]
        # Per hotel, also with several buildings: "room 101" must mean one room.
        constraints = [unique_alive("property", "number", name="rooms_room_number_unique_alive")]

    def __str__(self) -> str:
        return self.number

    def save(self, *args, **kwargs) -> None:
        self.number_key = natural_key(self.number)
        super().save(*args, **kwargs)

    def is_out_of_order(self) -> bool:
        if hasattr(self, "out_today"):
            return self.out_today
        return self.outages.on(timezone.localdate()).exists()


class OutageQuerySet(SoftDeleteQuerySet):
    def on(self, day) -> "OutageQuerySet":
        return self.filter(Q(valid_to__isnull=True) | Q(valid_to__gte=day), valid_from__lte=day)


class AliveOutages(AliveManager.from_queryset(OutageQuerySet)):
    pass


class AllOutages(AllObjectsManager.from_queryset(OutageQuerySet)):
    pass


class RoomOutage(BaseModel):
    """The room is out of order. Both days are included; no end means "until further notice"."""

    room = models.ForeignKey(Room, models.PROTECT, verbose_name=_("room"), related_name="outages")
    valid_from = models.DateField(_("from"))
    valid_to = models.DateField(_("until"), null=True, blank=True)
    reason = models.CharField(_("reason"), max_length=200)

    objects = AliveOutages()
    all_objects = AllOutages()

    class Meta:
        verbose_name = _("room outage")
        verbose_name_plural = _("room outages")
        ordering = ["-valid_from"]
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")),
                name="rooms_outage_valid_period",
            )
        ]

    def __str__(self) -> str:
        return f"{self.room}: {self.reason}"
