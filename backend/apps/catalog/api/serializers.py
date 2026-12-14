from rest_framework import serializers

from apps.catalog.models import HotelService, Service, ServiceCategory, ServicePrice
from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.nomenclatures.api.serializers import NomenclatureSerializer
from apps.nomenclatures.models import AgeGroup, VatCategory
from apps.organizations.api.serializers import in_scope
from apps.organizations.models import Outlet


class ServiceCategorySerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = ServiceCategory


class ServiceSerializer(NomenclatureSerializer):
    category = PublicIdRelatedField(queryset=ServiceCategory.objects.all())
    vat_category = PublicIdRelatedField(queryset=VatCategory.objects.all())

    class Meta(NomenclatureSerializer.Meta):
        model = Service
        fields = [*NomenclatureSerializer.Meta.fields, "category", "unit", "vat_category", "description"]


class HotelServiceSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    service = PublicIdRelatedField(queryset=Service.objects.all())
    outlet = PublicIdRelatedField(queryset=Outlet.objects.all(), scope=in_scope(Outlet))
    outlet_name = serializers.CharField(source="outlet.name", read_only=True)
    company_name = serializers.CharField(source="outlet.company.name", read_only=True)
    current_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True, allow_null=True)

    class Meta:
        model = HotelService
        fields = [
            "id",
            "service",
            "outlet",
            "outlet_name",
            "company_name",
            "current_price",
            "is_active",
            "is_deleted",
        ]
        read_only_fields = ["is_deleted"]


class ServicePriceSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    hotel_service = PublicIdRelatedField(
        queryset=HotelService.objects.all(), scope=in_scope(HotelService, "outlet__property")
    )
    age_group = PublicIdRelatedField(queryset=AgeGroup.objects.all(), allow_null=True, required=False)

    class Meta:
        model = ServicePrice
        fields = ["id", "hotel_service", "age_group", "price", "valid_from", "valid_to", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["hotel_service"]
