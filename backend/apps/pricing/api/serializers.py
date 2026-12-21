from django.utils.translation import get_language
from rest_framework import serializers

from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.nomenclatures.api.serializers import NomenclatureSerializer
from apps.nomenclatures.models import AgeGroup, MealPlan
from apps.organizations.api.serializers import in_scope, property_field
from apps.pricing.models import (
    CENT,
    ChildDiscount,
    DailyRate,
    ExtraPersonCharge,
    OccupancyDiscount,
    RateChange,
    RatePlan,
)
from apps.rooms.api.serializers import room_type_field
from apps.rooms.models import MAX_GUESTS


def price_field(**kwargs):
    return serializers.DecimalField(max_digits=10, decimal_places=2, **kwargs)


class RatePlanSerializer(NomenclatureSerializer):
    property = property_field()
    meal_plan = PublicIdRelatedField(queryset=MealPlan.objects.all())

    class Meta(NomenclatureSerializer.Meta):
        model = RatePlan
        fields = [
            *NomenclatureSerializer.Meta.fields,
            "property",
            "code",
            "meal_plan",
            "is_refundable",
            "free_cancellation_days",
            "late_penalty",
            "description",
        ]
        create_only_fields = ["property"]


# --------------------------------------------------------------------------
# Daily prices
# --------------------------------------------------------------------------
class PeriodSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()


class DailyRateSerializer(serializers.ModelSerializer):
    room_type = serializers.UUIDField(source="room_type.public_id")

    class Meta:
        model = DailyRate
        fields = ["room_type", "day", "price"]


class RoomTypePriceSerializer(serializers.Serializer):
    room_type = room_type_field()
    price = price_field(min_value=CENT, allow_null=True)


class SetPricesSerializer(PeriodSerializer):
    weekdays = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=7), allow_empty=False, max_length=7
    )
    prices = RoomTypePriceSerializer(many=True, allow_empty=False)


class SetPricesResultSerializer(serializers.Serializer):
    nights = serializers.IntegerField()


class RateChangeSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    room_type = serializers.UUIDField(source="room_type.public_id")
    weekdays = serializers.ListField(child=serializers.IntegerField())
    created_by = serializers.CharField(source="created_by.get_full_name", default=None, allow_null=True)

    class Meta:
        model = RateChange
        fields = ["id", "room_type", "date_from", "date_to", "weekdays", "price", "created_at", "created_by"]


# --------------------------------------------------------------------------
# Discounts and charges
# --------------------------------------------------------------------------
class AdjustmentSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    rate_plan = PublicIdRelatedField(queryset=RatePlan.objects.all(), scope=in_scope(RatePlan))
    room_type = room_type_field(allow_null=True, required=False)

    class Meta:
        fields = ["id", "rate_plan", "room_type", "mode", "value", "valid_from", "valid_to", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["rate_plan"]


class OccupancyDiscountSerializer(AdjustmentSerializer):
    class Meta(AdjustmentSerializer.Meta):
        model = OccupancyDiscount
        fields = [*AdjustmentSerializer.Meta.fields, "guests"]


class ExtraPersonChargeSerializer(AdjustmentSerializer):
    age_group = PublicIdRelatedField(queryset=AgeGroup.objects.all())

    class Meta(AdjustmentSerializer.Meta):
        model = ExtraPersonCharge
        fields = [*AdjustmentSerializer.Meta.fields, "age_group"]


class ChildDiscountSerializer(AdjustmentSerializer):
    age_group = PublicIdRelatedField(queryset=AgeGroup.objects.all())

    class Meta(AdjustmentSerializer.Meta):
        model = ChildDiscount
        fields = [*AdjustmentSerializer.Meta.fields, "age_group"]


# --------------------------------------------------------------------------
# Calculator
# --------------------------------------------------------------------------
class StaySerializer(serializers.Serializer):
    property = property_field()
    arrival = serializers.DateField()
    departure = serializers.DateField()
    adults = serializers.IntegerField(min_value=1, max_value=MAX_GUESTS)
    children_ages = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=17), max_length=MAX_GUESTS, default=list
    )


class LocalNameField(serializers.CharField):
    """The name of a shared record in the language of the user."""

    def __init__(self, **kwargs):
        super().__init__(read_only=True, **kwargs)

    def to_representation(self, value):
        return value.name_in(get_language())


class PriceLineSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["room", "discount", "child", "extra"])
    amount = price_field()
    guests = serializers.IntegerField(allow_null=True)
    age_group_name = LocalNameField(source="age_group", allow_null=True)


class PriceNightSerializer(serializers.Serializer):
    day = serializers.DateField()
    lines = PriceLineSerializer(many=True)
    total = price_field()


class LocalNamesField(serializers.ListField):
    """The names of several shared records in the language of the user."""

    child = serializers.CharField()

    def __init__(self, **kwargs):
        super().__init__(read_only=True, **kwargs)

    def to_representation(self, value):
        return [item.name_in(get_language()) for item in value.all()]


class OfferSerializer(serializers.Serializer):
    room_type = serializers.UUIDField(source="room_type.public_id")
    room_type_name = LocalNameField(source="room_type")
    amenities = LocalNamesField(source="room_type.amenities")
    rate_plan = serializers.UUIDField(source="rate_plan.public_id")
    rate_plan_name = LocalNameField(source="rate_plan")
    total = price_field(allow_null=True)
    nights = PriceNightSerializer(many=True)
    problems = serializers.ListField(child=serializers.CharField())
    full_price_for = serializers.IntegerField(
        allow_null=True,
        help_text="So few guests pay the price of the whole room, because the plan has no discount for them.",
    )
