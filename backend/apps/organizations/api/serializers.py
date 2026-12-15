from rest_framework import serializers

from apps.core.api.fields import CreateOnlyFieldsMixin, PublicIdRelatedField
from apps.organizations.access import accessible_companies, accessible_properties
from apps.organizations.models import (
    BankAccount,
    Building,
    Company,
    InvoiceBook,
    Outlet,
    Property,
    PropertyOperator,
)

CONTACT_FIELDS = ["country", "city", "postal_code", "address", "phone", "email", "website"]


def company_field(**kwargs):
    return PublicIdRelatedField(queryset=Company.objects.all(), scope=accessible_companies, **kwargs)


def property_field(**kwargs):
    return PublicIdRelatedField(queryset=Property.objects.all(), scope=accessible_properties, **kwargs)


def in_scope(model, path="property"):
    """``function(user) -> queryset`` of the records in the hotels of the user."""
    return lambda user: model.objects.filter(**{f"{path}__in": accessible_properties(user)})


class OptionSerializer(serializers.Serializer):
    """A record in a drop-down list."""

    id = serializers.UUIDField(source="public_id")
    name = serializers.CharField()
    is_active = serializers.BooleanField()


class CompanySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)

    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "name_latin",
            "eik",
            "vat_number",
            "manager_name",
            *CONTACT_FIELDS,
            "is_active",
            "notes",
            "is_deleted",
        ]
        read_only_fields = ["is_deleted"]


class BankAccountSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    company = company_field()
    iban = serializers.CharField(max_length=50)  # people type it with spaces

    class Meta:
        model = BankAccount
        fields = ["id", "company", "bank_name", "iban", "bic", "currency", "is_default", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["company"]


class InvoiceBookSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    company = company_field()
    property = property_field(allow_null=True, required=False)
    property_name = serializers.CharField(
        source="property.name", read_only=True, default=None, allow_null=True
    )
    next_number = serializers.IntegerField(required=False)

    class Meta:
        model = InvoiceBook
        fields = [
            "id",
            "company",
            "property",
            "property_name",
            "name",
            "start_number",
            "end_number",
            "next_number",
            "last_issued_on",
            "is_active",
            "is_deleted",
        ]
        read_only_fields = ["last_issued_on", "is_deleted"]
        create_only_fields = ["company"]


class PropertySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)

    class Meta:
        model = Property
        fields = [
            "id",
            "name",
            "name_latin",
            "property_type",
            "stars",
            "registration_number",
            "check_in_time",
            "check_out_time",
            *CONTACT_FIELDS,
            "is_active",
            "notes",
            "is_deleted",
        ]
        read_only_fields = ["is_deleted"]


class PropertyOperatorSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    property = property_field()
    company = company_field()
    company_name = serializers.CharField(source="company.name", read_only=True)

    class Meta:
        model = PropertyOperator
        fields = [
            "id",
            "property",
            "company",
            "company_name",
            "activity",
            "valid_from",
            "valid_to",
            "is_deleted",
        ]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["property"]


class BuildingSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    property = property_field()

    class Meta:
        model = Building
        fields = ["id", "property", "name", "description", "is_deleted"]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["property"]


class OutletSerializer(CreateOnlyFieldsMixin, serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    property = property_field()
    company = company_field()
    company_name = serializers.CharField(source="company.name", read_only=True)

    class Meta:
        model = Outlet
        fields = [
            "id",
            "property",
            "company",
            "company_name",
            "name",
            "outlet_type",
            "is_active",
            "is_deleted",
        ]
        read_only_fields = ["is_deleted"]
        create_only_fields = ["property"]


class UserAccessSerializer(serializers.Serializer):
    full_access = serializers.BooleanField()
    employer = company_field(allow_null=True)
    companies = company_field(many=True)
    properties = property_field(many=True)
