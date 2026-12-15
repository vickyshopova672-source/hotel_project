from django.conf import settings
from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.nomenclatures.models import (
    NAME_LENGTH,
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


class TranslationsField(serializers.DictField):
    """``{"en": "Breakfast"}``. Empty names are dropped."""

    child = serializers.CharField(max_length=NAME_LENGTH, allow_blank=True)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        allowed = {code for code, _name in settings.LANGUAGES} - {settings.LANGUAGE_CODE}
        unknown = sorted(value.keys() - allowed)
        if unknown:
            raise serializers.ValidationError(
                _("Unknown languages: %(codes)s") % {"codes": ", ".join(unknown)}
            )
        return {language: name for language, name in value.items() if name}


class NomenclatureSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    translations = TranslationsField(required=False)

    class Meta:
        fields = ["id", "name", "translations", "is_active", "is_deleted"]
        read_only_fields = ["is_deleted"]


class CountrySerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = Country
        fields = [*NomenclatureSerializer.Meta.fields, "code", "alpha3"]
        create_only_fields = ["code"]


class CurrencySerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = Currency
        fields = [*NomenclatureSerializer.Meta.fields, "code", "symbol"]
        create_only_fields = ["code"]


class VatCategorySerializer(NomenclatureSerializer):
    current_rate = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True, allow_null=True)

    class Meta(NomenclatureSerializer.Meta):
        model = VatCategory
        fields = [
            *NomenclatureSerializer.Meta.fields,
            "legal_ground",
            "is_accommodation",
            "is_penalty",
            "current_rate",
        ]


class VatRateSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    category = PublicIdRelatedField(queryset=VatCategory.objects.all())

    class Meta:
        model = VatRate
        fields = ["id", "category", "rate", "valid_from", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["category"]


class PaymentMethodSerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = PaymentMethod
        fields = [*NomenclatureSerializer.Meta.fields, "kind"]


class IdentityDocumentTypeSerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = IdentityDocumentType


class MealPlanSerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = MealPlan
        fields = [*NomenclatureSerializer.Meta.fields, "code", "breakfast", "lunch", "dinner"]


class AgeGroupSerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = AgeGroup
        fields = [*NomenclatureSerializer.Meta.fields, "from_age", "to_age"]


class AmenityCategorySerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = AmenityCategory


class AmenitySerializer(NomenclatureSerializer):
    category = PublicIdRelatedField(queryset=AmenityCategory.objects.all())

    class Meta(NomenclatureSerializer.Meta):
        model = Amenity
        fields = [*NomenclatureSerializer.Meta.fields, "category"]
