"""API for nomenclatures. Not limited by company or hotel: the lists are shared."""

from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.permissions import ANY_USER
from apps.core.api.viewsets import BaseModelViewSet
from apps.nomenclatures import services
from apps.nomenclatures.models import (
    AgeGroup,
    Amenity,
    AmenityCategory,
    Country,
    Currency,
    IdentityDocumentType,
    MealPlan,
    PaymentMethod,
    VatCategory,
    VatRate,
)

from .serializers import (
    AgeGroupSerializer,
    AmenityCategorySerializer,
    AmenitySerializer,
    CountrySerializer,
    CurrencySerializer,
    IdentityDocumentTypeSerializer,
    MealPlanSerializer,
    PaymentMethodSerializer,
    VatCategorySerializer,
    VatRateSerializer,
)


class NomenclatureViewSet(BaseModelViewSet):
    """CRUD + ``options/``: all records at once for drop-down lists, readable by every user."""

    permission_module = "nomenclatures"
    action_permissions = {"options": ANY_USER}
    filterset_fields = ["is_active"]
    search_fields = ["search_text"]
    ordering_fields = ["name", "is_active"]
    ordering = ["name", "id"]

    def save_record(self, instance) -> None:
        services.save_nomenclature(instance)

    @action(detail=False, methods=["get"], pagination_class=None, filter_backends=[])
    def options(self, request, *args, **kwargs):
        records = self.get_queryset().order_by(*self.ordering)
        return Response(self.get_serializer(records, many=True).data)


def documented(viewset):
    """Describes ``options/`` in the API schema with the serializer of the concrete view."""
    schema = extend_schema(responses={200: viewset.serializer_class(many=True)}, filters=False)
    return extend_schema_view(options=schema)(viewset)


@documented
class CountryViewSet(NomenclatureViewSet):
    queryset = Country.all_objects.all()
    serializer_class = CountrySerializer
    search_fields = ["search_text", "code", "alpha3"]
    ordering_fields = ["name", "code", "alpha3", "is_active"]


@documented
class CurrencyViewSet(NomenclatureViewSet):
    queryset = Currency.all_objects.all()
    serializer_class = CurrencySerializer
    search_fields = ["search_text", "code"]
    ordering_fields = ["name", "code", "is_active"]
    ordering = ["code", "id"]


@documented
class VatCategoryViewSet(NomenclatureViewSet):
    queryset = VatCategory.all_objects.prefetch_related("rates")
    serializer_class = VatCategorySerializer

    def save_record(self, instance) -> None:
        services.save_vat_category(instance)


class VatRateFilter(filters.FilterSet):
    category = filters.UUIDFilter(field_name="category__public_id")


class VatRateViewSet(BaseModelViewSet):
    queryset = VatRate.all_objects.select_related("category")
    serializer_class = VatRateSerializer
    permission_module = "nomenclatures"
    filterset_class = VatRateFilter
    search_fields = ["rate"]
    ordering_fields = ["rate", "valid_from"]
    ordering = ["-valid_from", "id"]

    def save_record(self, instance) -> None:
        services.save_vat_rate(instance)


@documented
class PaymentMethodViewSet(NomenclatureViewSet):
    queryset = PaymentMethod.all_objects.all()
    serializer_class = PaymentMethodSerializer
    ordering_fields = ["name", "kind", "is_active"]


@documented
class IdentityDocumentTypeViewSet(NomenclatureViewSet):
    queryset = IdentityDocumentType.all_objects.all()
    serializer_class = IdentityDocumentTypeSerializer


@documented
class MealPlanViewSet(NomenclatureViewSet):
    queryset = MealPlan.all_objects.all()
    serializer_class = MealPlanSerializer
    search_fields = ["search_text", "code"]
    ordering_fields = ["name", "code", "is_active"]


@documented
class AgeGroupViewSet(NomenclatureViewSet):
    queryset = AgeGroup.all_objects.all()
    serializer_class = AgeGroupSerializer
    ordering_fields = ["name", "from_age", "is_active"]
    ordering = ["from_age", "id"]

    def save_record(self, instance) -> None:
        services.save_age_group(instance)

    def perform_restore(self, instance) -> None:
        services.restore_age_group(instance)


@documented
class AmenityCategoryViewSet(NomenclatureViewSet):
    queryset = AmenityCategory.all_objects.all()
    serializer_class = AmenityCategorySerializer


@documented
class AmenityViewSet(NomenclatureViewSet):
    queryset = Amenity.all_objects.select_related("category")
    serializer_class = AmenitySerializer
    search_fields = ["search_text", "category__search_text"]
    ordering_fields = ["name", "category__name", "is_active"]
    ordering = ["category__name", "name", "id"]
