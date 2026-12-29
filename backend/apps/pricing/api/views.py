"""API for room prices, limited to the hotels of the user."""

from django.db.models import Q
from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.viewsets import GenericViewSet

from apps.core.api.permissions import ANY_USER, ModulePermission
from apps.core.api.viewsets import BaseModelViewSet
from apps.core.models import ALIVE
from apps.organizations.access import accessible_properties
from apps.pricing import services
from apps.pricing.calculator import calculate_offers
from apps.pricing.models import (
    ChildDiscount,
    DailyRate,
    ExtraPersonCharge,
    OccupancyDiscount,
    PaymentPolicy,
    RateChange,
    RatePlan,
)

from .serializers import (
    ChildDiscountSerializer,
    DailyRateSerializer,
    ExtraPersonChargeSerializer,
    OccupancyDiscountSerializer,
    OfferSerializer,
    PaymentPolicySerializer,
    PeriodSerializer,
    PolicyPreviewSerializer,
    PolicyTermsSerializer,
    RateChangeSerializer,
    RatePlanSerializer,
    SetPricesResultSerializer,
    SetPricesSerializer,
    StaySerializer,
)


class RatePlanFilter(filters.FilterSet):
    property = filters.UUIDFilter(field_name="property__public_id")


class PaymentPolicyViewSet(BaseModelViewSet):
    queryset = PaymentPolicy.all_objects.select_related("property")
    serializer_class = PaymentPolicySerializer
    permission_module = "prices"
    action_permissions = {"preview": "prices.view", "options": ANY_USER}
    filterset_class = RatePlanFilter
    search_fields = ["search_text"]
    ordering_fields = ["name", "is_default", "is_active"]
    ordering = ["-is_default", "name", "id"]

    def scope_queryset(self, queryset):
        return queryset.filter(property__in=accessible_properties(self.request.user))

    def save_record(self, instance) -> None:
        services.save_policy(instance)

    def perform_soft_delete(self, instance) -> None:
        services.delete_policy(instance)

    def perform_restore(self, instance) -> None:
        services.restore_policy(instance)

    @extend_schema(responses={200: PaymentPolicySerializer(many=True)}, filters=True)
    @action(
        detail=False,
        methods=["get"],
        pagination_class=None,
        filter_backends=[filters.DjangoFilterBackend],
    )
    def options(self, request, *args, **kwargs):
        """For drop-down lists: all policies (of one hotel with ``?property=``), for every user."""
        records = self.filter_queryset(self.get_queryset()).order_by("-is_default", "name")
        return Response(self.get_serializer(records, many=True).data)

    @extend_schema(request=PolicyTermsSerializer, responses={200: PolicyPreviewSerializer})
    @action(detail=False, methods=["post"])
    def preview(self, request, *args, **kwargs):
        """The conditions in words and with an example. Saves nothing."""
        serializer = PolicyTermsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = PaymentPolicy(**serializer.validated_data)
        services.check_terms(policy)
        return Response(PolicyPreviewSerializer(services.preview(policy.terms())).data)


class RatePlanViewSet(BaseModelViewSet):
    queryset = RatePlan.all_objects.select_related("property", "meal_plan", "policy")
    serializer_class = RatePlanSerializer
    permission_module = "prices"
    filterset_class = RatePlanFilter
    search_fields = ["search_text", "code", "meal_plan__search_text"]
    ordering_fields = ["name", "code", "meal_plan__name", "is_active"]
    ordering = ["name", "id"]

    def scope_queryset(self, queryset):
        return queryset.filter(property__in=accessible_properties(self.request.user))

    def save_record(self, instance) -> None:
        services.save_rate_plan(instance)

    @extend_schema(
        parameters=[PeriodSerializer], responses={200: DailyRateSerializer(many=True)}, filters=False
    )
    @action(detail=True, methods=["get"], pagination_class=None, filter_backends=[])
    def prices(self, request, *args, **kwargs):
        """The daily prices in a period. A night that is not listed has no price."""
        serializer = PeriodSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        period = serializer.validated_data
        services.check_period(**period)
        rates = (
            DailyRate.objects.filter(rate_plan=self.get_object(), price__isnull=False)
            .filter(day__gte=period["date_from"], day__lte=period["date_to"])
            .filter(room_type__deleted_marker=ALIVE)
            .select_related("room_type")
            .order_by("day", "room_type_id")
        )
        return Response(DailyRateSerializer(rates, many=True).data)

    @extend_schema(request=SetPricesSerializer, responses={200: SetPricesResultSerializer})
    @action(detail=True, methods=["post"], url_path="set-prices")
    def set_prices(self, request, *args, **kwargs):
        """Sets prices for a period; ``null`` stops the sale. Room types not given are not changed."""
        plan = self.get_object()
        serializer = SetPricesSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        prices = {row["room_type"]: row["price"] for row in data.pop("prices")}
        return Response({"nights": services.set_prices(plan, prices=prices, **data)})


class PlanPartFilter(filters.FilterSet):
    rate_plan = filters.UUIDFilter(field_name="rate_plan__public_id")


class RateChangeViewSet(mixins.ListModelMixin, GenericViewSet):
    """Who set which prices and when."""

    queryset = RateChange.objects.select_related("room_type", "created_by")
    serializer_class = RateChangeSerializer
    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    permission_module = "prices"
    filterset_class = PlanPartFilter
    ordering_fields = ["created_at", "date_from", "date_to"]
    ordering = ["-id"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return queryset
        return queryset.filter(rate_plan__property__in=accessible_properties(self.request.user))


class AdjustmentViewSet(BaseModelViewSet):
    permission_module = "prices"
    filterset_class = PlanPartFilter

    def scope_queryset(self, queryset):
        # Those of a deleted room type are shown again when it is restored.
        return queryset.filter(
            Q(room_type__isnull=True) | Q(room_type__deleted_marker=ALIVE),
            rate_plan__property__in=accessible_properties(self.request.user),
        )

    def save_record(self, instance) -> None:
        services.save_adjustment(instance)

    def perform_restore(self, instance) -> None:
        services.restore_adjustment(instance)


class OccupancyDiscountViewSet(AdjustmentViewSet):
    queryset = OccupancyDiscount.all_objects.select_related("rate_plan", "room_type")
    serializer_class = OccupancyDiscountSerializer
    search_fields = ["room_type__search_text", "value"]
    ordering_fields = ["room_type__name", "guests", "value", "valid_from"]
    ordering = ["room_type__name", "guests", "valid_from", "id"]


class ExtraPersonChargeViewSet(AdjustmentViewSet):
    queryset = ExtraPersonCharge.all_objects.select_related("rate_plan", "room_type", "age_group")
    serializer_class = ExtraPersonChargeSerializer
    search_fields = ["room_type__search_text", "age_group__search_text", "value"]
    ordering_fields = ["room_type__name", "age_group__from_age", "value", "valid_from"]
    ordering = ["room_type__name", "age_group__from_age", "valid_from", "id"]


class ChildDiscountViewSet(AdjustmentViewSet):
    queryset = ChildDiscount.all_objects.select_related("rate_plan", "room_type", "age_group")
    serializer_class = ChildDiscountSerializer
    search_fields = ["room_type__search_text", "age_group__search_text", "value"]
    ordering_fields = ["room_type__name", "age_group__from_age", "value", "valid_from"]
    ordering = ["room_type__name", "age_group__from_age", "valid_from", "id"]


class PriceQuoteViewSet(GenericViewSet):
    """The price of a stay. Stores nothing, so the right to view prices is enough."""

    queryset = RatePlan.objects.none()  # only for the API description
    serializer_class = StaySerializer
    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    permission_module = "prices"
    action_permissions = {"create": "prices.view"}
    pagination_class = None

    @extend_schema(request=StaySerializer, responses={200: OfferSerializer(many=True)})
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        offers = calculate_offers(data.pop("property"), **data)
        return Response(OfferSerializer(offers, many=True).data)
