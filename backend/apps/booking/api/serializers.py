from django.utils.translation import get_language
from rest_framework import serializers

from apps.booking.models import BookingPage
from apps.core.api.fields import PublicIdRelatedField
from apps.organizations.models import Property
from apps.pricing.api.serializers import LocalNameField, StaySerializer
from apps.pricing.models import LatePenalty, RatePlan
from apps.reservations.models import Reservation
from apps.rooms.models import RoomType

MAX_PARTY = 10


# --------------------------------------------------------------------------
# For the staff
# --------------------------------------------------------------------------
class BookingPageSerializer(serializers.ModelSerializer):
    rate_plans = PublicIdRelatedField(queryset=RatePlan.objects.all(), many=True, required=False)

    class Meta:
        model = BookingPage
        fields = ["is_open", "slug", "rate_plans", "hold_days", "notify_email", "privacy_url"]

    def to_internal_value(self, data):
        # Before the check that the address is not taken.
        return super().to_internal_value(
            {**data, **({"slug": str(data["slug"]).lower()} if "slug" in data else {})}
        )


class PlanChoiceSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="public_id")
    name = LocalNameField(source="*")


class BookingPageStateSerializer(serializers.Serializer):
    page = BookingPageSerializer(allow_null=True)
    # All plans of the hotel, to choose from.
    plans = PlanChoiceSerializer(many=True)


# --------------------------------------------------------------------------
# For everybody: only what a guest needs to know
# --------------------------------------------------------------------------
class PublicHotelSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    privacy_url = serializers.CharField(source="booking_page.privacy_url")

    class Meta:
        model = Property
        fields = [
            "name",
            "stars",
            "city",
            "address",
            "phone",
            "email",
            "check_in_time",
            "check_out_time",
            "privacy_url",
        ]
        read_only_fields = fields

    def get_name(self, hotel: Property) -> str:
        return hotel.name if get_language() == "bg" else hotel.name_latin or hotel.name


class PublicStaySerializer(StaySerializer):
    property = None
    adults = serializers.IntegerField(min_value=1, max_value=MAX_PARTY)
    children_ages = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=17), max_length=MAX_PARTY, default=list
    )


class PublicOfferSerializer(serializers.Serializer):
    room_type = serializers.UUIDField(source="room_type.public_id")
    room_type_name = LocalNameField(source="room_type")
    amenities = serializers.SerializerMethodField()
    rate_plan = serializers.UUIDField(source="rate_plan.public_id")
    rate_plan_name = LocalNameField(source="rate_plan")
    is_refundable = serializers.BooleanField(source="rate_plan.is_refundable")
    free_cancellation_days = serializers.IntegerField(source="rate_plan.free_cancellation_days")
    late_penalty = serializers.ChoiceField(source="rate_plan.late_penalty", choices=LatePenalty.choices)
    total = serializers.DecimalField(max_digits=10, decimal_places=2)

    def get_amenities(self, offer) -> list[str]:
        return [amenity.name_in(get_language()) for amenity in offer.room_type.amenities.all()]


class RoomRequestSerializer(PublicStaySerializer):
    room_type = PublicIdRelatedField(queryset=RoomType.objects.all())
    rate_plan = PublicIdRelatedField(queryset=RatePlan.objects.all())
    expected_total = serializers.DecimalField(max_digits=10, decimal_places=2)
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100)
    email = serializers.EmailField(max_length=254)
    phone = serializers.RegexField(r"^[0-9+() /.-]{6,50}$")
    notes = serializers.CharField(max_length=1000, allow_blank=True, default="")
    # Hidden on the page: only programs fill it in.
    website = serializers.CharField(max_length=200, allow_blank=True, default="")

    def validate_website(self, value: str) -> str:
        if value:
            raise serializers.ValidationError("This field must be empty.")
        return value


class RoomRequestResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reservation
        fields = ["number", "hold_until"]
        read_only_fields = fields
