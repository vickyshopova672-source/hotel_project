from rest_framework import serializers

from apps.esti.models import EstiFile, EstiHotel, RowKind


class EstiFileSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    created_by = serializers.CharField(source="created_by.get_full_name", default=None, allow_null=True)

    class Meta:
        model = EstiFile
        fields = [
            "id",
            "created_at",
            "created_by",
            "state",
            "new_count",
            "changed_count",
            "cancelled_count",
        ]
        read_only_fields = fields


class EstiChangeSerializer(serializers.Serializer):
    guest = serializers.UUIDField(source="guest.public_id")
    name = serializers.CharField(source="guest.full_name")
    reservation = serializers.UUIDField(source="guest.reserved_room.reservation.public_id")
    reservation_number = serializers.IntegerField(source="guest.reserved_room.reservation.number")
    arrived_at = serializers.DateTimeField(source="guest.arrived_at", allow_null=True)
    kind = serializers.ChoiceField(choices=RowKind.choices)
    missing = serializers.ListField(child=serializers.CharField())


class EstiSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = EstiHotel
        fields = ["unique_number", "start_on"]


class EstiStateSerializer(serializers.Serializer):
    settings = EstiSettingsSerializer(allow_null=True)
    waiting = EstiFileSerializer(allow_null=True)
    # Empty while a file is waiting: they depend on its answer.
    changes = EstiChangeSerializer(many=True)
