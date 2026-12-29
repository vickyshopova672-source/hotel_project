from django.utils.translation import get_language
from rest_framework import serializers

from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.nomenclatures.api.serializers import NomenclatureSerializer
from apps.nomenclatures.models import AgeGroup, MealPlan
from apps.organizations.api.serializers import in_scope, property_field
from apps.pricing.models import (
    CENT,
    MAX_DAYS,
    ChildDiscount,
    DailyRate,
    ExtraPersonCharge,
    OccupancyDiscount,
    PaymentPolicy,
    RateChange,
    RatePlan,
)
from apps.pricing.policies import MAX_STEPS, ShareKind, describe
from apps.pricing.services import default_policy, terms_of
from apps.rooms.api.serializers import room_type_field
from apps.rooms.models import MAX_GUESTS


def price_field(**kwargs):
    return serializers.DecimalField(max_digits=10, decimal_places=2, **kwargs)


def policy_field(**kwargs):
    return PublicIdRelatedField(
        queryset=PaymentPolicy.objects.all(),
        scope=in_scope(PaymentPolicy),
        allow_null=True,
        required=False,
        **kwargs,
    )


class PolicyStepSerializer(serializers.Serializer):
    """The cost of a cancellation later than ``days`` days before the arrival."""

    days = serializers.IntegerField(min_value=0, max_value=MAX_DAYS)
    kind = serializers.ChoiceField(choices=ShareKind.choices)
    value = serializers.IntegerField(min_value=0, max_value=100, default=0, help_text="Nights or percent.")


TERMS_FIELDS = [
    "prepay_kind",
    "prepay_value",
    "prepay_days_after",
    "prepay_days_before",
    "release_unpaid",
    "rest_days_before",
    "is_refundable",
    "steps",
    "no_show_kind",
    "no_show_value",
]


class PolicyTermsSerializer(serializers.ModelSerializer):
    """Only the conditions, to be explained before they are saved."""

    steps = PolicyStepSerializer(many=True, required=False, max_length=MAX_STEPS)

    class Meta:
        model = PaymentPolicy
        fields = TERMS_FIELDS


class PolicyExampleSerializer(serializers.Serializer):
    arrival = serializers.DateField()
    departure = serializers.DateField()
    night_price = price_field()
    total = price_field()
    conditions = serializers.ListField(child=serializers.CharField())


class PolicyPreviewSerializer(serializers.Serializer):
    description = serializers.ListField(child=serializers.CharField())
    example = PolicyExampleSerializer(help_text="A stay that is booked today.")


class PaymentPolicySerializer(NomenclatureSerializer):
    property = property_field()
    steps = PolicyStepSerializer(many=True, required=False, max_length=MAX_STEPS)
    description = serializers.SerializerMethodField(help_text="The conditions in words.")

    class Meta(NomenclatureSerializer.Meta):
        model = PaymentPolicy
        fields = [
            *NomenclatureSerializer.Meta.fields,
            "property",
            "is_default",
            *TERMS_FIELDS,
            "description",
        ]
        create_only_fields = ["property"]

    def get_description(self, policy: PaymentPolicy) -> list[str]:
        return describe(policy.terms())


class RatePlanSerializer(NomenclatureSerializer):
    property = property_field()
    meal_plan = PublicIdRelatedField(queryset=MealPlan.objects.all())
    policy = policy_field(help_text="Null: the default one of the hotel.")
    policy_name = serializers.SerializerMethodField(help_text="The one that is used.")
    conditions = serializers.SerializerMethodField(help_text="Payment and cancellation in words.")

    class Meta(NomenclatureSerializer.Meta):
        model = RatePlan
        fields = [
            *NomenclatureSerializer.Meta.fields,
            "property",
            "code",
            "meal_plan",
            "policy",
            "policy_name",
            "conditions",
            "description",
        ]
        create_only_fields = ["property"]

    def _policy(self, plan: RatePlan) -> PaymentPolicy | None:
        if plan.policy:
            return plan.policy
        defaults = self.context.setdefault("default_policies", {})
        if plan.property_id not in defaults:
            defaults[plan.property_id] = default_policy(plan.property_id)
        return defaults[plan.property_id]

    def get_policy_name(self, plan: RatePlan) -> str:
        policy = self._policy(plan)
        return policy.name_in(get_language()) if policy else ""

    def get_conditions(self, plan: RatePlan) -> list[str]:
        return describe(terms_of(self._policy(plan)))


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
        fields = [*AdjustmentSerializer.Meta.fields, "age_group", "free_guests"]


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
    missing = serializers.ChoiceField(
        choices=["price", "charge"],
        allow_null=True,
        help_text="What has to be entered in the rate plan, so that it can be sold.",
    )
    missing_day = serializers.DateField(allow_null=True, help_text="The first night without a price.")
    conditions = serializers.ListField(
        child=serializers.CharField(), help_text="When it is paid and what a cancellation costs."
    )
    full_price_for = serializers.IntegerField(
        allow_null=True,
        help_text="So few guests pay the price of the whole room, because the plan has no discount for them.",
    )
