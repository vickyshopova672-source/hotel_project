from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.nomenclatures.api.serializers import NomenclatureSerializer
from apps.nomenclatures.models import Amenity
from apps.organizations.access import accessible_properties
from apps.organizations.api.serializers import property_field
from apps.organizations.models import Building
from apps.rooms.models import MAX_FLOOR, MIN_FLOOR, Room, RoomOutage, RoomType

MAX_BULK = 500


def in_scope(model, path="property"):
    """``function(user) -> queryset`` of the records in the hotels of the user."""
    return lambda user: model.objects.filter(**{f"{path}__in": accessible_properties(user)})


def room_type_field(**kwargs):
    return PublicIdRelatedField(queryset=RoomType.objects.all(), scope=in_scope(RoomType), **kwargs)


def building_field(**kwargs):
    return PublicIdRelatedField(queryset=Building.objects.all(), scope=in_scope(Building), **kwargs)


def room_field(**kwargs):
    return PublicIdRelatedField(queryset=Room.objects.all(), scope=in_scope(Room), **kwargs)


def amenities_field(**kwargs):
    return PublicIdRelatedField(queryset=Amenity.objects.all(), many=True, required=False, **kwargs)


class RoomTypeSerializer(NomenclatureSerializer):
    property = property_field()
    amenities = amenities_field()

    class Meta(NomenclatureSerializer.Meta):
        model = RoomType
        fields = [
            *NomenclatureSerializer.Meta.fields,
            "property",
            "code",
            "description",
            "standard_occupancy",
            "max_adults",
            "max_children",
            "max_occupancy",
            "amenities",
        ]
        create_only_fields = ["property"]


class RoomSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    property = property_field()
    building = building_field(allow_null=True, required=False)
    building_name = serializers.CharField(
        source="building.name", read_only=True, default=None, allow_null=True
    )
    room_type = room_type_field()
    amenities = amenities_field()
    out_of_order = serializers.BooleanField(source="is_out_of_order", read_only=True)

    class Meta:
        model = Room
        fields = [
            "id",
            "property",
            "number",
            "floor",
            "building",
            "building_name",
            "room_type",
            "amenities",
            "is_active",
            "out_of_order",
            "notes",
            "is_deleted",
        ]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["property"]


class RoomOutageSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    room = room_field()
    room_number = serializers.CharField(source="room.number", read_only=True)

    class Meta:
        model = RoomOutage
        fields = ["id", "room", "room_number", "valid_from", "valid_to", "reason", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["room"]


# --------------------------------------------------------------------------
# Many rooms at once
# --------------------------------------------------------------------------
class NewRoomSerializer(serializers.ModelSerializer):
    building = building_field(allow_null=True, required=False)
    room_type = room_type_field()

    class Meta:
        model = Room
        fields = ["number", "floor", "building", "room_type"]


class RoomBulkCreateSerializer(serializers.Serializer):
    property = property_field()
    rooms = NewRoomSerializer(many=True, allow_empty=False, max_length=MAX_BULK)
    dry_run = serializers.BooleanField(default=False, help_text="Only check, create nothing.")


class RowErrorSerializer(serializers.Serializer):
    index = serializers.IntegerField(help_text="Position in ``rooms``, from 0.")
    message = serializers.CharField()


class RoomBulkResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    errors = RowErrorSerializer(many=True)


class RoomBulkUpdateSerializer(serializers.Serializer):
    """Only the fields that are sent are changed."""

    rooms = room_field(many=True, allow_empty=False)
    room_type = room_type_field(required=False)
    building = building_field(required=False, allow_null=True)
    floor = serializers.IntegerField(required=False, min_value=MIN_FLOOR, max_value=MAX_FLOOR)
    is_active = serializers.BooleanField(required=False)
    add_amenities = amenities_field()
    remove_amenities = amenities_field()

    def validate_rooms(self, rooms):
        if len(rooms) > MAX_BULK:
            raise serializers.ValidationError(_("Select at most %(count)s rooms.") % {"count": MAX_BULK})
        return rooms


class RoomBulkUpdateResultSerializer(serializers.Serializer):
    updated = serializers.IntegerField()
