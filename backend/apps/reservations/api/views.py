"""API for reservations, limited to the hotels of the user."""

from django.db import models, transaction
from django.db.models import Exists, Max, Min, OuterRef, Q
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django_filters import rest_framework as filters
from drf_spectacular.helpers import forced_singular_serializer
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.viewsets import GenericViewSet

from apps.core.api.permissions import ModulePermission
from apps.core.api.viewsets import BaseModelViewSet
from apps.core.exceptions import ForbiddenError
from apps.core.models import ALIVE
from apps.organizations.access import accessible_properties
from apps.pricing.calculator import calculate_offers
from apps.reservations import services
from apps.reservations.availability import free_by_night, free_rooms_for
from apps.reservations.models import DROPPED, Payment, Reservation, ReservedRoom, Status
from apps.reservations.selectors import room_chart

from .serializers import (
    ChartPeriodSerializer,
    FreeRoomSerializer,
    PaymentSerializer,
    ReasonSerializer,
    ReservationSerializer,
    ReservedRoomSerializer,
    RoomChartSerializer,
    RoomOfferSerializer,
    RoomSearchSerializer,
)


def check_may_set_price(user, values: dict, instance: ReservedRoom | None = None) -> None:
    """A price different from the calculated one needs a right of its own."""
    agreed = instance.manual_price if instance else None
    if values.get("manual_price", agreed) != agreed and not user.has_permission("reservations.price"):
        raise ForbiddenError(_("You are not allowed to change the calculated price."))


def _reason(request) -> str:
    serializer = ReasonSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data["reason"]


# --------------------------------------------------------------------------
# Reservations
# --------------------------------------------------------------------------
class Period(models.TextChoices):
    ARRIVING = "arriving", gettext_lazy("Arriving today")
    DEPARTING = "departing", gettext_lazy("Departing today")
    UPCOMING = "upcoming", gettext_lazy("Upcoming")
    CURRENT = "current", gettext_lazy("Staying tonight")
    PAST = "past", gettext_lazy("Past")


class ReservationFilter(filters.FilterSet):
    """A reservation is listed if at least one of its rooms fits."""

    property = filters.UUIDFilter(field_name="property__public_id")
    status = filters.ChoiceFilter(choices=Status.choices, method="by_status")
    period = filters.ChoiceFilter(choices=Period.choices, method="by_period")

    class Meta:
        model = Reservation
        fields = ["source"]

    def by_status(self, queryset, _name, value):
        return queryset.filter(Exists(ReservedRoom.objects.filter(reservation=OuterRef("pk"), status=value)))

    def by_period(self, queryset, _name, value):
        today = timezone.localdate()
        conditions = {
            Period.ARRIVING: Q(arrival=today),
            Period.DEPARTING: Q(departure=today),
            Period.UPCOMING: Q(arrival__gt=today),
            Period.CURRENT: Q(arrival__lte=today, departure__gt=today),
            Period.PAST: Q(departure__lte=today),
        }
        rooms = ReservedRoom.objects.filter(conditions[value], reservation=OuterRef("pk"))
        return queryset.filter(Exists(rooms.exclude(status__in=DROPPED)))


class ReservationViewSet(BaseModelViewSet):
    queryset = Reservation.all_objects.select_related("property", "client", "payer").prefetch_related(
        "rooms__room_type", "rooms__rate_plan", "rooms__room", "rooms__nights", "payments"
    )
    serializer_class = ReservationSerializer
    permission_module = "reservations"
    filterset_class = ReservationFilter
    search_fields = ["number", "client__display_name", "client__phone", "client__email", "external_reference"]
    ordering_fields = ["number", "client__display_name", "property__name", "first_arrival", "last_departure"]
    ordering = ["-id"]

    def scope_queryset(self, queryset):
        alive = Q(rooms__deleted_marker=ALIVE)
        return queryset.filter(property__in=accessible_properties(self.request.user)).annotate(
            first_arrival=Min("rooms__arrival", filter=alive),
            last_departure=Max("rooms__departure", filter=alive),
        )

    @transaction.atomic
    def perform_create(self, serializer) -> None:
        values = dict(serializer.validated_data)
        rooms, confirmed = values.pop("rooms"), values.pop("confirmed", True)
        for room in rooms:
            check_may_set_price(self.request.user, room)
        reservation = Reservation(**values)
        rooms = [ReservedRoom(**room) for room in rooms]
        services.create_reservation(reservation, rooms, confirmed=confirmed)
        serializer.instance = reservation

    def save_record(self, instance) -> None:
        services.save_reservation(instance)

    def perform_restore(self, instance) -> None:
        services.restore_reservation(instance)

    def _changed(self) -> Response:
        return Response(self.get_serializer(self.get_object()).data)

    @extend_schema(request=None, responses={200: ReservationSerializer})
    @action(detail=True, methods=["post"])
    def confirm(self, request, *args, **kwargs):
        services.confirm(self.get_object())
        return self._changed()

    @extend_schema(request=ReasonSerializer, responses={200: ReservationSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, *args, **kwargs):
        services.cancel(self.get_object(), reason=_reason(request))
        return self._changed()


# --------------------------------------------------------------------------
# Reserved rooms
# --------------------------------------------------------------------------
class ReservationPartFilter(filters.FilterSet):
    reservation = filters.UUIDFilter(field_name="reservation__public_id")


class ReservationPartViewSet(BaseModelViewSet):
    permission_module = "reservations"
    filterset_class = ReservationPartFilter

    def scope_queryset(self, queryset):
        hotels = accessible_properties(self.request.user)
        return queryset.filter(reservation__property__in=hotels, reservation__deleted_marker=ALIVE)


class ReservedRoomViewSet(ReservationPartViewSet):
    queryset = ReservedRoom.all_objects.select_related(
        "reservation__property", "room_type", "rate_plan", "room"
    ).prefetch_related("nights")
    serializer_class = ReservedRoomSerializer
    search_fields = ["room_type__search_text", "room__number"]
    ordering_fields = ["arrival", "departure", "room_type__name", "room__number_key", "price", "status"]
    ordering = ["arrival", "id"]

    def perform_create(self, serializer) -> None:
        check_may_set_price(self.request.user, serializer.validated_data)
        super().perform_create(serializer)

    def perform_update(self, serializer) -> None:
        check_may_set_price(self.request.user, serializer.validated_data, serializer.instance)
        super().perform_update(serializer)

    def save_record(self, instance) -> None:
        if instance.pk is None:
            instance.status = services.new_room_status(instance.reservation)
        services.save_reserved_room(instance)

    def perform_soft_delete(self, instance) -> None:
        services.delete_room(instance)

    def perform_restore(self, instance) -> None:
        services.restore_room(instance)

    def _changed(self) -> Response:
        return Response(self.get_serializer(self.get_object()).data)

    @extend_schema(responses={200: FreeRoomSerializer(many=True)}, filters=False)
    @action(detail=True, methods=["get"], url_path="free-rooms", pagination_class=None, filter_backends=[])
    def free_rooms(self, request, *args, **kwargs):
        """The rooms that can be given for the whole stay, including the one given now."""
        rooms = free_rooms_for(self.get_object()).order_by("floor", "number_key")
        return Response(FreeRoomSerializer(rooms, many=True).data)

    @extend_schema(request=ReasonSerializer, responses={200: ReservedRoomSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, *args, **kwargs):
        services.cancel_room(self.get_object(), reason=_reason(request))
        return self._changed()

    @extend_schema(request=None, responses={200: ReservedRoomSerializer})
    @action(detail=True, methods=["post"], url_path="no-show")
    def no_show(self, request, *args, **kwargs):
        services.mark_no_show(self.get_object())
        return self._changed()

    @extend_schema(request=None, responses={200: ReservedRoomSerializer})
    @action(detail=True, methods=["post"])
    def reopen(self, request, *args, **kwargs):
        services.reopen_room(self.get_object())
        return self._changed()


class PaymentViewSet(ReservationPartViewSet):
    queryset = Payment.all_objects.select_related("reservation", "method")
    serializer_class = PaymentSerializer
    search_fields = ["amount", "notes", "method__search_text"]
    ordering_fields = ["paid_on", "amount", "method__name"]
    ordering = ["-paid_on", "-id"]

    def save_record(self, instance) -> None:
        services.save_payment(instance)

    def perform_soft_delete(self, instance) -> None:
        services.delete_payment(instance)

    def perform_restore(self, instance) -> None:
        services.restore_payment(instance)


# --------------------------------------------------------------------------
# Search for a free room
# --------------------------------------------------------------------------
class RoomOfferViewSet(GenericViewSet):
    """What can be reserved for given dates and guests, with price and number of free rooms."""

    queryset = Reservation.objects.none()  # only for the API description
    serializer_class = RoomSearchSerializer
    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    permission_module = "reservations"
    action_permissions = {"create": "reservations.view"}
    pagination_class = None

    @extend_schema(request=RoomSearchSerializer, responses={200: RoomOfferSerializer(many=True)})
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        hotel, reserved = data.pop("property"), data.pop("reserved_room", None)
        offers = calculate_offers(hotel, **data)
        free = free_by_night(hotel, data["arrival"], data["departure"], exclude=reserved)
        for offer in offers:
            offer.free = max(0, min(free[offer.room_type.pk].values()))
        return Response(RoomOfferSerializer(offers, many=True).data)


class RoomChartViewSet(GenericViewSet):
    """Who stays in which room, day by day."""

    queryset = Reservation.objects.none()  # only for the API description
    serializer_class = ChartPeriodSerializer
    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    permission_module = "reservations"
    pagination_class = None
    filter_backends = []

    @extend_schema(
        parameters=[ChartPeriodSerializer], responses={200: forced_singular_serializer(RoomChartSerializer)}
    )
    def list(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        period = serializer.validated_data
        chart = room_chart(period["property"], period["date_from"], period["days"])
        return Response(RoomChartSerializer(chart).data)
