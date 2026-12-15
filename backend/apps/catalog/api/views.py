"""The list of services is shared; what a hotel offers is limited to the hotels of the user."""

from django_filters import rest_framework as filters

from apps.catalog import services
from apps.catalog.models import HotelService, Service, ServiceCategory, ServicePrice
from apps.core.api.viewsets import BaseModelViewSet
from apps.nomenclatures.api.views import NomenclatureViewSet, documented
from apps.organizations.access import accessible_properties

from .serializers import (
    HotelServiceSerializer,
    ServiceCategorySerializer,
    ServicePriceSerializer,
    ServiceSerializer,
)


@documented
class ServiceCategoryViewSet(NomenclatureViewSet):
    queryset = ServiceCategory.all_objects.all()
    serializer_class = ServiceCategorySerializer


class ServiceFilter(filters.FilterSet):
    category = filters.UUIDFilter(field_name="category__public_id")


@documented
class ServiceViewSet(NomenclatureViewSet):
    queryset = Service.all_objects.select_related("category", "vat_category")
    serializer_class = ServiceSerializer
    filterset_fields = None
    filterset_class = ServiceFilter
    search_fields = ["search_text", "category__search_text"]
    ordering_fields = ["name", "category__name", "unit", "is_active"]
    ordering = ["category__name", "name", "id"]


class HotelServiceFilter(filters.FilterSet):
    property = filters.UUIDFilter(field_name="outlet__property__public_id")
    outlet = filters.UUIDFilter(field_name="outlet__public_id")
    company = filters.UUIDFilter(field_name="outlet__company__public_id")
    category = filters.UUIDFilter(field_name="service__category__public_id")


class HotelServiceViewSet(BaseModelViewSet):
    queryset = HotelService.all_objects.select_related("service", "outlet__company").prefetch_related(
        "prices"
    )
    serializer_class = HotelServiceSerializer
    permission_module = "services"
    filterset_class = HotelServiceFilter
    search_fields = ["service__search_text", "outlet__name", "outlet__company__name"]
    ordering_fields = ["service__name", "outlet__name", "outlet__company__name", "is_active"]
    ordering = ["service__name", "id"]

    def scope_queryset(self, queryset):
        return queryset.filter(outlet__property__in=accessible_properties(self.request.user))

    def save_record(self, instance) -> None:
        services.save_hotel_service(instance)


class ServicePriceFilter(filters.FilterSet):
    hotel_service = filters.UUIDFilter(field_name="hotel_service__public_id")


class ServicePriceViewSet(BaseModelViewSet):
    queryset = ServicePrice.all_objects.select_related("hotel_service", "age_group")
    serializer_class = ServicePriceSerializer
    permission_module = "services"
    filterset_class = ServicePriceFilter
    search_fields = ["price", "age_group__search_text"]
    ordering_fields = ["price", "valid_from", "valid_to", "age_group__from_age"]
    ordering = ["-valid_from", "age_group__from_age", "id"]

    def scope_queryset(self, queryset):
        hotels = accessible_properties(self.request.user)
        return queryset.filter(hotel_service__outlet__property__in=hotels)

    def save_record(self, instance) -> None:
        services.save_price(instance)

    def perform_restore(self, instance) -> None:
        services.restore_price(instance)
