from django.utils import timezone
from django.utils.translation import get_language
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.catalog.models import HotelService
from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.nomenclatures.models import AgeGroup, PaymentMethod
from apps.organizations.api.serializers import in_scope, property_field
from apps.parties.models import Client
from apps.pricing.api.serializers import (
    LocalNameField,
    LocalNamesField,
    OfferSerializer,
    StaySerializer,
    policy_field,
    price_field,
)
from apps.pricing.models import RatePlan
from apps.pricing.policies import (
    Prepayment,
    Terms,
    cancellation_text,
    conditions,
    prepayment_text,
    rest_text,
)
from apps.reservations.charges import invoiced_ids, proposed_penalty
from apps.reservations.folio import Line, LineState
from apps.reservations.models import (
    OPEN,
    Charge,
    Guest,
    Payment,
    Reservation,
    ReservedNight,
    ReservedRoom,
    RoomStay,
    Status,
)
from apps.reservations.selectors import AwaitedKind
from apps.rooms.api.serializers import room_field, room_type_field
from apps.rooms.models import MAX_GUESTS, Room, RoomOutage


def child_ages_field(**kwargs):
    return serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=17), max_length=MAX_GUESTS, **kwargs
    )


# --------------------------------------------------------------------------
# Reserved rooms
# --------------------------------------------------------------------------
class ReservedNightSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReservedNight
        fields = ["day", "calculated", "amount"]


class RoomStaySerializer(serializers.ModelSerializer):
    number = serializers.CharField(source="room.number")

    class Meta:
        model = RoomStay
        fields = ["number", "start", "end"]
        read_only_fields = fields


class NewReservedRoomSerializer(serializers.ModelSerializer):
    """A room inside a reservation that is being created."""

    id = serializers.UUIDField(source="public_id", read_only=True)
    room_type = room_type_field()
    room_type_name = LocalNameField(source="room_type")
    rate_plan = PublicIdRelatedField(queryset=RatePlan.objects.all(), scope=in_scope(RatePlan))
    rate_plan_name = LocalNameField(source="rate_plan")
    policy = policy_field(help_text="Null: that of the rate plan. Another one needs a reason.")
    policy_name = LocalNameField(source="policy", default=None, allow_null=True)
    conditions = serializers.SerializerMethodField(
        help_text="What a cancellation costs; for an inquiry also when it is paid."
    )
    room = room_field(allow_null=True, required=False)
    room_number = serializers.CharField(source="room.number", read_only=True, default=None, allow_null=True)
    children_ages = child_ages_field(required=False)
    calculated_price = price_field(read_only=True, allow_null=True)
    nights = ReservedNightSerializer(many=True, read_only=True)
    guest_count = serializers.IntegerField(read_only=True, help_text="Entered in the register.")
    room_stays = RoomStaySerializer(many=True, read_only=True)
    cancellation_penalty = serializers.SerializerMethodField(
        help_text="Proposed by the rate plan for a cancellation today; null if it cannot be cancelled."
    )
    no_show_penalty = serializers.SerializerMethodField(help_text="The same for a no-show.")

    class Meta:
        model = ReservedRoom
        fields = [
            "id",
            "room_type",
            "room_type_name",
            "rate_plan",
            "rate_plan_name",
            "policy",
            "policy_name",
            "policy_reason",
            "conditions",
            "room",
            "room_number",
            "arrival",
            "departure",
            "adults",
            "children_ages",
            "status",
            "cancellation_reason",
            "price",
            "calculated_price",
            "manual_price",
            "manual_price_reason",
            "nights",
            "guest_count",
            "present_count",
            "room_stays",
            "cancellation_penalty",
            "no_show_penalty",
            "checked_in_at",
            "checked_out_at",
            "is_deleted",
        ]
        read_only_fields = [
            "status",
            "cancellation_reason",
            "price",
            "checked_in_at",
            "checked_out_at",
            "is_deleted",
        ]

    def get_conditions(self, reserved: ReservedRoom) -> list[str]:
        if reserved.status not in OPEN:
            return []
        terms, today = Terms.from_dict(reserved.terms), timezone.localdate()
        if reserved.status == Status.INQUIRY:
            return conditions(terms, reserved.night_amounts, arrival=reserved.arrival, booked_on=today)
        return cancellation_text(terms, reserved.night_amounts, arrival=reserved.arrival, on=today)

    @extend_schema_field(price_field(allow_null=True))
    def get_cancellation_penalty(self, reserved: ReservedRoom):
        if reserved.status not in OPEN:
            return None
        return f"{proposed_penalty(reserved):.2f}"

    @extend_schema_field(price_field(allow_null=True))
    def get_no_show_penalty(self, reserved: ReservedRoom):
        if reserved.status != Status.CONFIRMED:
            return None
        return f"{proposed_penalty(reserved, no_show=True):.2f}"


class ReservedRoomSerializer(CreateOnlyFieldsMixin, NewReservedRoomSerializer):
    reservation = PublicIdRelatedField(queryset=Reservation.objects.all(), scope=in_scope(Reservation))

    class Meta(NewReservedRoomSerializer.Meta):
        fields = [*NewReservedRoomSerializer.Meta.fields, "reservation"]
        create_only_fields = ["reservation"]


class FreeRoomSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    room_type_name = LocalNameField(source="room_type")
    amenities = LocalNamesField(help_text="What this room has besides those of its type.")

    class Meta:
        model = Room
        fields = ["id", "number", "floor", "room_type_name", "amenities"]


class MoveSerializer(serializers.Serializer):
    room = room_field()


class CheckInSerializer(serializers.Serializer):
    guests = PublicIdRelatedField(
        queryset=Guest.objects.all(),
        scope=in_scope(Guest, "reserved_room__reservation__property"),
        many=True,
        required=False,
        help_text="Those who have arrived; the others are expected. Without it: all that are entered.",
    )
    from_today = serializers.BooleanField(
        default=False,
        help_text="Changes the arrival to today: adds the nights before it, or drops the missed ones.",
    )
    room = PublicIdRelatedField(
        queryset=Room.objects.all(),
        scope=in_scope(Room),
        required=False,
        help_text="Instead of the one given.",
    )


class ArrivalTodaySerializer(serializers.Serializer):
    """What happens if the stay begins today instead of on the agreed day."""

    nights = serializers.IntegerField(help_text="Added nights; below zero: missed and not paid.")
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, help_text="Change of the price.")
    price = serializers.DecimalField(max_digits=10, decimal_places=2, help_text="The new price of the stay.")
    problem = serializers.CharField(help_text="Why it is not possible; empty if it is.")
    free_rooms = FreeRoomSerializer(many=True)


class CheckOutSerializer(serializers.Serializer):
    charge_unused = serializers.BooleanField(
        default=False, help_text="On earlier departure: the guests still pay for the nights left."
    )


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=200, allow_blank=True, default="")


def penalty_field(**kwargs):
    return price_field(min_value=0, required=False, allow_null=True, **kwargs)


class PenaltySerializer(serializers.Serializer):
    """Without ``penalty`` the proposed one is charged; another amount needs a reason."""

    penalty = penalty_field()
    penalty_reason = serializers.CharField(max_length=200, allow_blank=True, default="")


class RoomCancelSerializer(ReasonSerializer, PenaltySerializer):
    pass


class RoomPenaltySerializer(serializers.Serializer):
    reserved_room = PublicIdRelatedField(
        queryset=ReservedRoom.objects.all(), scope=in_scope(ReservedRoom, "reservation__property")
    )
    amount = price_field(min_value=0)


class SettlementQuerySerializer(serializers.Serializer):
    rooms = RoomPenaltySerializer(many=True, allow_empty=False, help_text="The dropped rooms.")


class SettlementSerializer(serializers.Serializer):
    paid = price_field()
    penalty = price_field()
    other = price_field(help_text="Rooms that stay, services and earlier penalties.")
    kept = price_field()
    to_return = price_field()
    left_to_pay = price_field()


class ReservationCancelSerializer(ReasonSerializer):
    penalties = RoomPenaltySerializer(
        many=True, required=False, help_text="Rooms that are not here get the proposed penalty."
    )
    penalty_reason = serializers.CharField(max_length=200, allow_blank=True, default="")


# --------------------------------------------------------------------------
# Reservations
# --------------------------------------------------------------------------
class ReservationSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    property = property_field()
    property_name = serializers.CharField(source="property.name", read_only=True)
    client = PublicIdRelatedField(queryset=Client.objects.all())
    client_name = serializers.CharField(source="client.display_name", read_only=True)
    payer = PublicIdRelatedField(queryset=Client.objects.all(), allow_null=True, required=False)
    payer_name = serializers.CharField(
        source="payer.display_name", read_only=True, default=None, allow_null=True
    )
    confirmed = serializers.BooleanField(
        write_only=True,
        required=False,
        help_text="Only when creating; true by default. An inquiry needs hold_until.",
    )
    deposit_text = serializers.SerializerMethodField(help_text="What the client has to pay and until when.")
    rooms = NewReservedRoomSerializer(many=True)
    status = serializers.ChoiceField(choices=Status.choices, read_only=True)
    arrival = serializers.DateField(read_only=True)
    departure = serializers.DateField(read_only=True)
    total = price_field(read_only=True)
    charged = price_field(read_only=True, help_text="Services and penalties; already in the total.")
    paid = price_field(read_only=True)
    balance = price_field(read_only=True)

    class Meta:
        model = Reservation
        fields = [
            "id",
            "number",
            "property",
            "property_name",
            "client",
            "client_name",
            "payer",
            "payer_name",
            "source",
            "external_reference",
            "confirmed",
            "hold_until",
            "is_expired",
            "deposit_amount",
            "deposit_due",
            "deposit_manual",
            "deposit_reason",
            "release_unpaid",
            "deposit_text",
            "notes",
            "rooms",
            "status",
            "arrival",
            "departure",
            "total",
            "charged",
            "paid",
            "balance",
            "is_deleted",
        ]
        read_only_fields = ["number", "is_expired", "is_deleted"]
        create_only_fields = ["property", "rooms", "confirmed"]

    def get_deposit_text(self, reservation: Reservation) -> str:
        if reservation.status == Status.INQUIRY and not reservation.deposit_amount:
            return ""  # the conditions of the rooms say what will be asked for
        # It is given up only while it has a term: not after a payment, nor when it was taken back.
        deposit = Prepayment(
            reservation.deposit_amount, reservation.deposit_due, release=reservation.hold_until is not None
        )
        text = prepayment_text(deposit, reservation.arrival, paid=reservation.paid, on=timezone.localdate())
        if reservation.rest_due and reservation.balance > 0:
            return f"{text} {rest_text(reservation.rest_due)}"
        return text

    def get_fields(self):
        fields = super().get_fields()
        if fields["confirmed"].read_only:
            del fields["confirmed"]
        return fields


class AwaitedSerializer(serializers.Serializer):
    """A payment that is late or due soon."""

    reservation = serializers.UUIDField(source="reservation.public_id")
    number = serializers.IntegerField(source="reservation.number")
    client_name = serializers.CharField(source="reservation.client.display_name")
    property_name = serializers.CharField(source="reservation.property.name")
    arrival = serializers.DateField(source="reservation.arrival")
    kind = serializers.ChoiceField(choices=AwaitedKind.choices)
    due = serializers.DateField()
    amount = price_field()
    paid = price_field(source="reservation.paid")
    is_late = serializers.BooleanField()


class RoomSearchSerializer(StaySerializer):
    reserved_room = PublicIdRelatedField(
        queryset=ReservedRoom.objects.all(),
        scope=in_scope(ReservedRoom, "reservation__property"),
        allow_null=True,
        required=False,
        help_text="The one being changed: its own room counts as free.",
    )


class RoomOfferSerializer(OfferSerializer):
    free = serializers.IntegerField(help_text="Free rooms of the type for the whole stay.")


class FolioLineSerializer(serializers.Serializer):
    day = serializers.DateField()
    description = serializers.SerializerMethodField(help_text="The room type, or the service.")
    room_number = serializers.CharField(
        source="reserved_room.room.number", default=None, allow_null=True, read_only=True
    )
    amount = price_field()
    paid = price_field(help_text="The part covered by the payments.")
    state = serializers.ChoiceField(choices=LineState.choices)

    def get_description(self, line: Line) -> str:
        if line.charge:
            return line.charge.description_in(get_language())
        return line.reserved_room.room_type.name_in(get_language())


class NextNightsSerializer(serializers.Serializer):
    nights = serializers.IntegerField()
    until = serializers.DateField(help_text="The last night that will be covered.")
    amount = price_field()


class FolioSerializer(serializers.Serializer):
    """What is paid, night by night, and what may be asked for now."""

    total = price_field()
    paid = price_field()
    balance = price_field()
    nights = FolioLineSerializer(many=True)
    charges = FolioLineSerializer(many=True)
    deposit = price_field(allow_null=True, help_text="What is left of the prepayment.")
    next_nights = NextNightsSerializer(many=True, help_text="For one more night, for two and so on.")


class PaymentSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    reservation = PublicIdRelatedField(queryset=Reservation.objects.all(), scope=in_scope(Reservation))
    method = PublicIdRelatedField(queryset=PaymentMethod.objects.all())
    method_name = LocalNameField(source="method")

    class Meta:
        model = Payment
        fields = [
            "id",
            "reservation",
            "paid_on",
            "amount",
            "is_refund",
            "method",
            "method_name",
            "notes",
            "is_deleted",
        ]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["reservation"]


# --------------------------------------------------------------------------
# Services and penalties
# --------------------------------------------------------------------------
class ChargeSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    """The kind, the text, the unit and the VAT come from the service."""

    id = serializers.UUIDField(source="public_id", read_only=True)
    reservation = PublicIdRelatedField(queryset=Reservation.objects.all(), scope=in_scope(Reservation))
    reserved_room = PublicIdRelatedField(
        queryset=ReservedRoom.objects.all(),
        scope=in_scope(ReservedRoom, "reservation__property"),
        allow_null=True,
        required=False,
    )
    hotel_service = PublicIdRelatedField(
        queryset=HotelService.objects.all(),
        scope=in_scope(HotelService, "outlet__property"),
        allow_null=True,
        required=False,
    )
    age_group = PublicIdRelatedField(queryset=AgeGroup.objects.all(), allow_null=True, required=False)
    company_name = serializers.CharField(source="company.name", read_only=True, default=None, allow_null=True)
    unit_price = price_field(
        min_value=0, required=False, allow_null=True, help_text="Empty: the price from the price list."
    )
    list_price = price_field(read_only=True, allow_null=True)
    amount = price_field(read_only=True)
    vat_category_name = LocalNameField(source="vat_category")
    is_invoiced = serializers.SerializerMethodField()

    class Meta:
        model = Charge
        fields = [
            "id",
            "reservation",
            "reserved_room",
            "kind",
            "hotel_service",
            "age_group",
            "company_name",
            "day",
            "description",
            "translations",
            "unit",
            "quantity",
            "unit_price",
            "list_price",
            "price_reason",
            "amount",
            "vat_category_name",
            "is_cancelled",
            "cancellation_reason",
            "is_invoiced",
            "is_deleted",
        ]
        read_only_fields = [
            "kind",
            "description",
            "translations",
            "unit",
            "is_cancelled",
            "cancellation_reason",
            "is_deleted",
        ]
        create_only_fields = ["reservation"]

    def get_is_invoiced(self, charge: Charge) -> bool:
        cache = self.context.setdefault("invoiced", {})
        if charge.reservation_id not in cache:
            cache[charge.reservation_id] = invoiced_ids(charge.reservation)
        return charge.pk in cache[charge.reservation_id]


class ServiceOfferSerializer(serializers.ModelSerializer):
    """A service that can be added to a reservation in this hotel."""

    id = serializers.UUIDField(source="public_id")
    name = LocalNameField(source="service")
    unit = serializers.CharField(source="service.unit")
    outlet_name = serializers.CharField(source="outlet.name")
    company_name = serializers.CharField(source="outlet.company.name")
    current_price = price_field(allow_null=True)

    class Meta:
        model = HotelService
        fields = ["id", "name", "unit", "outlet_name", "company_name", "current_price"]
        read_only_fields = fields


class HotelQuerySerializer(serializers.Serializer):
    property = property_field()


# --------------------------------------------------------------------------
# Guests
# --------------------------------------------------------------------------
class GuestSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    """Whole numbers are only accepted, never returned; see the action ``reveal``."""

    id = serializers.UUIDField(source="public_id", read_only=True)
    reserved_room = PublicIdRelatedField(
        queryset=ReservedRoom.objects.all(), scope=in_scope(ReservedRoom, "reservation__property")
    )
    client = PublicIdRelatedField(queryset=Client.objects.all(), allow_null=True, required=False)
    copy_from = PublicIdRelatedField(
        queryset=Guest.objects.all(),
        scope=in_scope(Guest, "reserved_room__reservation__property"),
        write_only=True,
        required=False,
        help_text="An earlier stay of the same person: the numbers that are not sent are taken from it.",
    )
    personal_number = serializers.CharField(max_length=20, allow_blank=True, required=False, write_only=True)
    personal_number_masked = serializers.CharField(read_only=True)
    document_number = serializers.CharField(max_length=20, allow_blank=True, required=False, write_only=True)
    document_number_masked = serializers.CharField(read_only=True)
    missing = serializers.ListField(
        child=serializers.CharField(), read_only=True, help_text="Required by the register, not entered."
    )
    reservation = serializers.UUIDField(source="reserved_room.reservation.public_id", read_only=True)
    reservation_number = serializers.IntegerField(source="reserved_room.reservation.number", read_only=True)
    room_number = serializers.CharField(
        source="reserved_room.room.number", read_only=True, default=None, allow_null=True
    )
    departure = serializers.DateField(source="reserved_room.departure", read_only=True)
    room_status = serializers.ChoiceField(
        source="reserved_room.status", choices=Status.choices, read_only=True
    )

    class Meta:
        model = Guest
        fields = [
            "id",
            "reserved_room",
            "reservation",
            "reservation_number",
            "room_number",
            "room_status",
            "departure",
            "client",
            "copy_from",
            "full_name",
            "first_name",
            "middle_name",
            "last_name",
            "birth_date",
            "sex",
            "citizenship",
            "personal_number",
            "personal_number_masked",
            "document_type",
            "document_number",
            "document_number_masked",
            "document_issued_on",
            "document_country",
            "missing",
            "arrived_at",
            "left_at",
            "is_deleted",
        ]
        read_only_fields = ["full_name", "arrived_at", "left_at", "is_deleted"]
        extra_kwargs = {"birth_date": {"required": True, "allow_null": False}}
        create_only_fields = ["reserved_room", "copy_from"]


class GuestQuerySerializer(serializers.Serializer):
    query = serializers.CharField(
        min_length=3, max_length=100, help_text="Name, whole personal number or whole document number."
    )


class GuestNumbersSerializer(serializers.Serializer):
    personal_number = serializers.CharField()
    document_number = serializers.CharField()


# --------------------------------------------------------------------------
# Room chart
# --------------------------------------------------------------------------
class ChartPeriodSerializer(serializers.Serializer):
    property = property_field()
    date_from = serializers.DateField()
    days = serializers.IntegerField(min_value=1, max_value=62, default=14)


class ChartTypeSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="room_type.public_id")
    name = LocalNameField(source="room_type")
    free = serializers.ListField(child=serializers.IntegerField(), help_text="For every night in turn.")


class ChartRoomSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    room_type = serializers.UUIDField(source="room_type.public_id")

    class Meta:
        model = Room
        fields = ["id", "number", "floor", "room_type"]
        read_only_fields = fields


class ChartEarlierRoomSerializer(serializers.Serializer):
    room = serializers.UUIDField()
    date_from = serializers.DateField()
    date_to = serializers.DateField()


class ChartStaySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    reservation = serializers.UUIDField(source="reservation.public_id")
    number = serializers.IntegerField(source="reservation.number")
    client_name = serializers.CharField(source="reservation.client.display_name")
    room = serializers.UUIDField(source="room.public_id", default=None, allow_null=True)
    room_type = serializers.UUIDField(source="room_type.public_id")
    children_ages = child_ages_field()
    room_since = serializers.DateField(help_text="Later than the arrival if the guests were moved.")
    earlier_rooms = ChartEarlierRoomSerializer(many=True)

    class Meta:
        model = ReservedRoom
        fields = [
            "id",
            "room_since",
            "earlier_rooms",
            "reservation",
            "number",
            "client_name",
            "room",
            "room_type",
            "arrival",
            "departure",
            "adults",
            "children_ages",
            "status",
        ]
        read_only_fields = fields


class ChartOutageSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    room = serializers.UUIDField(source="room.public_id")

    class Meta:
        model = RoomOutage
        fields = ["id", "room", "valid_from", "valid_to", "reason"]
        read_only_fields = fields


class RoomChartSerializer(serializers.Serializer):
    types = ChartTypeSerializer(many=True)
    rooms = ChartRoomSerializer(many=True)
    stays = ChartStaySerializer(many=True)
    outages = ChartOutageSerializer(many=True)
