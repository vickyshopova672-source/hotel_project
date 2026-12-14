from rest_framework import serializers

from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.core.api.serializers import HistoryEntrySerializer
from apps.nomenclatures.api.serializers import NomenclatureSerializer
from apps.organizations.api.serializers import CONTACT_FIELDS
from apps.parties.models import (
    Client,
    Supplier,
    SupplierBankAccount,
    SupplierCategory,
    SupplierContact,
)

BUSINESS_FIELDS = ["eik", "vat_number", "manager_name"]


class ClientSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    is_anonymized = serializers.BooleanField(read_only=True)

    class Meta:
        model = Client
        fields = [
            "id",
            "kind",
            "display_name",
            "first_name",
            "middle_name",
            "last_name",
            "birth_date",
            "citizenship",
            "company_name",
            *BUSINESS_FIELDS,
            *CONTACT_FIELDS,
            "language",
            "marketing_consent",
            "marketing_consent_at",
            "marketing_consent_source",
            "is_active",
            "notes",
            "is_anonymized",
            "is_deleted",
        ]
        read_only_fields = ["display_name", "marketing_consent_at", "is_deleted"]
        create_only_fields = ["kind"]
        validators = []  # checked in the services, with messages per field


class ClientDataExportSerializer(serializers.Serializer):
    client = ClientSerializer()
    history = HistoryEntrySerializer(many=True)
    related = serializers.DictField(
        child=serializers.ListField(child=serializers.DictField()), help_text="What other modules keep."
    )


class SupplierCategorySerializer(NomenclatureSerializer):
    class Meta(NomenclatureSerializer.Meta):
        model = SupplierCategory


class SupplierSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    category = PublicIdRelatedField(queryset=SupplierCategory.objects.all(), allow_null=True, required=False)

    class Meta:
        model = Supplier
        fields = [
            "id",
            "name",
            "category",
            *BUSINESS_FIELDS,
            *CONTACT_FIELDS,
            "payment_term_days",
            "is_active",
            "notes",
            "is_deleted",
        ]
        read_only_fields = ["is_deleted"]
        validators = []


class SupplierContactSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    supplier = PublicIdRelatedField(queryset=Supplier.objects.all())

    class Meta:
        model = SupplierContact
        fields = ["id", "supplier", "name", "position", "phone", "email", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["supplier"]


class SupplierBankAccountSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    supplier = PublicIdRelatedField(queryset=Supplier.objects.all())
    iban = serializers.CharField(max_length=50)  # people type it with spaces

    class Meta:
        model = SupplierBankAccount
        fields = ["id", "supplier", "bank_name", "iban", "bic", "currency", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["supplier"]
