"""API for rooms, limited to the hotels of the user."""

from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.permissions import ANY_USER
from apps.core.api.viewsets import BaseModelViewSet
from apps.organizations.access import accessible_properties
from apps.rooms import services
from apps.rooms.models import Room, RoomOutage, RoomType

from .serializers import (
    RoomBulkCreateSerializer,
    RoomBulkResultSerializer,
    RoomBulkUpdateResultSerializer,
    RoomBulkUpdateSerializer,
    RoomOutageSerializer,
    RoomSerializer,
    RoomTypeSerializer,
)


class RoomTypeFilter(filters.FilterSet):
    property = filters.UUIDFilter(field_name="property__public_id")


class RoomTypeViewSet(BaseModelViewSet):
    queryset = RoomType.all_objects.select_related("property").prefetch_related("amenities")
    serializer_class = RoomTypeSerializer
    permission_module = "rooms"
    action_permissions = {"options": ANY_USER}
    filterset_class = RoomTypeFilter
    search_fields = ["search_text", "code"]
    ordering_fields = ["name", "code", "standard_occupancy", "max_occupancy", "is_active"]
    ordering = ["name", "id"]

    def scope_queryset(self, queryset):
        return queryset.filter(property__in=accessible_properties(self.request.user))

    def save_record(self, instance) -> None:
        services.save_room_type(instance)

    @extend_schema(responses={200: RoomTypeSerializer(many=True)}, filters=True)
    @action(
        detail=False,
        methods=["get"],
        pagination_class=None,
        filter_backends=[filters.DjangoFilterBackend],
    )
    def options(self, request, *args, **kwargs):
        """For drop-down lists: all types (of one hotel with ``?property=``), for every user."""
        records = self.filter_queryset(self.get_queryset()).order_by("name")
        return Response(self.get_serializer(records, many=True).data)


class RoomFilter(filters.FilterSet):
    property = filters.UUIDFilter(field_name="property__public_id")
    building = filters.UUIDFilter(field_name="building__public_id")
    room_type = filters.UUIDFilter(field_name="room_type__public_id")

    class Meta:
        model = Room
        fields = ["floor", "is_active"]


class RoomViewSet(BaseModelViewSet):
    queryset = Room.all_objects.select_related("property", "building", "room_type").prefetch_related(
        "amenities"
    )
    serializer_class = RoomSerializer
    permission_module = "rooms"
    filterset_class = RoomFilter
    search_fields = ["number", "room_type__search_text", "building__name", "notes"]
    ordering_fields = ["number_key", "floor", "room_type__name", "building__name", "is_active"]
    ordering = ["floor", "number_key", "id"]

    def scope_queryset(self, queryset):
        return queryset.filter(property__in=accessible_properties(self.request.user)).with_state()

    def save_record(self, instance) -> None:
        services.save_room(instance)

    @extend_schema(request=RoomBulkCreateSerializer, responses={200: RoomBulkResultSerializer})
    @action(detail=False, methods=["post"], url_path="bulk-create")
    def bulk_create(self, request, *args, **kwargs):
        """Creates all rooms or, if ``errors`` is not empty, none of them."""
        serializer = RoomBulkCreateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        hotel = data["property"]
        rooms = [Room(property=hotel, **row) for row in data["rooms"]]
        if data["dry_run"]:
            errors = services.check_new_rooms(hotel, rooms)
        else:
            errors = services.bulk_create_rooms(hotel, rooms)
        created = 0 if errors or data["dry_run"] else len(rooms)
        return Response(RoomBulkResultSerializer({"created": created, "errors": errors}).data)

    @extend_schema(request=RoomBulkUpdateSerializer, responses={200: RoomBulkUpdateResultSerializer})
    @action(detail=False, methods=["post"], url_path="bulk-update")
    def bulk_update(self, request, *args, **kwargs):
        """The same change for all given rooms."""
        serializer = RoomBulkUpdateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        updated = services.bulk_update_rooms(
            data.pop("rooms"),
            add_amenities=data.pop("add_amenities", []),
            remove_amenities=data.pop("remove_amenities", []),
            changes=data,
        )
        return Response({"updated": updated})


class RoomOutageFilter(filters.FilterSet):
    property = filters.UUIDFilter(field_name="room__property__public_id")
    room = filters.UUIDFilter(field_name="room__public_id")


class RoomOutageViewSet(BaseModelViewSet):
    queryset = RoomOutage.all_objects.select_related("room")
    serializer_class = RoomOutageSerializer
    permission_module = "rooms"
    filterset_class = RoomOutageFilter
    search_fields = ["room__number", "reason"]
    ordering_fields = ["room__number_key", "valid_from", "valid_to"]
    ordering = ["-valid_from", "id"]

    def scope_queryset(self, queryset):
        # Outages of a deleted room are shown again when the room is restored.
        return queryset.filter(
            room__in=Room.objects.filter(property__in=accessible_properties(self.request.user))
        )

    def save_record(self, instance) -> None:
        services.save_outage(instance)

    def perform_restore(self, instance) -> None:
        services.restore_outage(instance)
