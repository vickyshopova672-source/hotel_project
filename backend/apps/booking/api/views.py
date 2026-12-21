from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView
from rest_framework.viewsets import ViewSet

from apps.booking import services
from apps.booking.models import BookingPage
from apps.core.api.permissions import ModulePermission
from apps.organizations.access import accessible_properties
from apps.pricing.models import RatePlan
from apps.reservations.models import ReservedRoom

from .serializers import (
    BookingPageSerializer,
    BookingPageStateSerializer,
    PublicHotelSerializer,
    PublicOfferSerializer,
    PublicStaySerializer,
    RoomRequestResultSerializer,
    RoomRequestSerializer,
)

VISITOR_FIELDS = ("first_name", "last_name", "email", "phone", "notes")


# --------------------------------------------------------------------------
# For the staff
# --------------------------------------------------------------------------
@extend_schema(parameters=[OpenApiParameter("public_id", OpenApiTypes.UUID, OpenApiParameter.PATH)])
class BookingPageViewSet(ViewSet):
    """The settings of the booking page. ``public_id`` is that of the hotel."""

    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    permission_module = "properties"
    lookup_field = "public_id"
    lookup_value_regex = "[0-9a-f-]{36}"

    def _hotel(self):
        hotels = accessible_properties(self.request.user).alive()
        return get_object_or_404(hotels, public_id=self.kwargs["public_id"])

    def _state(self, hotel) -> Response:
        page = BookingPage.objects.filter(property=hotel).first()
        plans = RatePlan.objects.filter(property=hotel, is_active=True)
        return Response(BookingPageStateSerializer({"page": page, "plans": plans}).data)

    @extend_schema(responses=BookingPageStateSerializer)
    def retrieve(self, request, public_id):
        return self._state(self._hotel())

    @extend_schema(request=BookingPageSerializer, responses=BookingPageStateSerializer)
    @transaction.atomic
    def partial_update(self, request, public_id):
        hotel = self._hotel()
        page = BookingPage.objects.select_for_update().filter(property=hotel).first()
        serializer = BookingPageSerializer(page, data=request.data, partial=page is not None)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        plans = values.pop("rate_plans", None)
        page = page or BookingPage(property=hotel)
        for name, value in values.items():
            setattr(page, name, value)
        services.save_page(page, plans)
        return self._state(hotel)


# --------------------------------------------------------------------------
# For everybody
# --------------------------------------------------------------------------
class PublicView(APIView):
    """Without an account, also when somebody is logged in: nothing depends on who asks."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "booking_search"

    def page(self) -> BookingPage:
        page = services.open_page(self.kwargs["slug"])
        if page is None:
            raise Http404
        return page

    def validated(self, serializer_class) -> dict:
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        return dict(serializer.validated_data)


class PublicHotelView(PublicView):
    @extend_schema(responses=PublicHotelSerializer)
    def get(self, request, slug):
        return Response(PublicHotelSerializer(self.page().property).data)


class PublicOffersView(PublicView):
    @extend_schema(request=PublicStaySerializer, responses=PublicOfferSerializer(many=True))
    def post(self, request, slug):
        page = self.page()
        offers = services.find_offers(page, **self.validated(PublicStaySerializer))
        return Response(PublicOfferSerializer(offers, many=True).data)


class PublicRequestView(PublicView):
    throttle_scope = "booking_request"

    @extend_schema(request=RoomRequestSerializer, responses={201: RoomRequestResultSerializer})
    def post(self, request, slug):
        page = self.page()
        data = self.validated(RoomRequestSerializer)
        del data["website"]
        expected_total = data.pop("expected_total")
        visitor = services.Visitor(**{name: data.pop(name) for name in VISITOR_FIELDS})
        reservation = services.request_room(
            page, ReservedRoom(**data), visitor, expected_total=expected_total
        )
        return Response(RoomRequestResultSerializer(reservation).data, status=status.HTTP_201_CREATED)
