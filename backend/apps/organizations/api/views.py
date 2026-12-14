"""API for companies, hotels and user access. Everything is limited to the user's scope."""

from django.shortcuts import get_object_or_404
from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.permissions import ANY_USER, ModulePermission
from apps.core.api.viewsets import BaseModelViewSet
from apps.organizations import services
from apps.organizations.access import accessible_companies, accessible_properties, set_user_access
from apps.organizations.models import (
    BankAccount,
    Building,
    Company,
    InvoiceBook,
    Outlet,
    Property,
    PropertyOperator,
    UserAccess,
)

from .serializers import (
    BankAccountSerializer,
    BuildingSerializer,
    CompanySerializer,
    InvoiceBookSerializer,
    OptionSerializer,
    OutletSerializer,
    PropertyOperatorSerializer,
    PropertySerializer,
    UserAccessSerializer,
)


class OptionsMixin:
    """``options/``: names for drop-down lists, for every user, within their scope."""

    action_permissions = {"options": ANY_USER}

    @extend_schema(responses={200: OptionSerializer(many=True)}, filters=False)
    @action(detail=False, methods=["get"], pagination_class=None, filter_backends=[])
    def options(self, request, *args, **kwargs):
        records = self.get_queryset().order_by("-is_active", "name")
        return Response(OptionSerializer(records, many=True).data)


# --------------------------------------------------------------------------
# Companies
# --------------------------------------------------------------------------
class CompanyViewSet(OptionsMixin, BaseModelViewSet):
    queryset = Company.all_objects.all()
    serializer_class = CompanySerializer
    permission_module = "companies"
    filterset_fields = ["is_active"]
    search_fields = ["name", "name_latin", "eik", "vat_number", "city"]
    ordering_fields = ["name", "eik", "city", "is_active"]
    ordering = ["name", "id"]

    def scope_queryset(self, queryset):
        return queryset.filter(pk__in=accessible_companies(self.request.user))

    def save_record(self, instance) -> None:
        services.save_company(instance, actor=self.request.user)

    def perform_soft_delete(self, instance) -> None:
        services.delete_company(instance)


class CompanyFilter(filters.FilterSet):
    company = filters.UUIDFilter(field_name="company__public_id")


class CompanyChildViewSet(BaseModelViewSet):
    permission_module = "companies"
    filterset_class = CompanyFilter

    def scope_queryset(self, queryset):
        return queryset.filter(company__in=accessible_companies(self.request.user))


class BankAccountViewSet(CompanyChildViewSet):
    queryset = BankAccount.all_objects.select_related("company")
    serializer_class = BankAccountSerializer
    search_fields = ["bank_name", "iban"]
    ordering_fields = ["bank_name", "iban", "currency"]
    ordering = ["-is_default", "bank_name", "id"]

    def save_record(self, instance) -> None:
        services.save_bank_account(instance)

    def perform_restore(self, instance) -> None:
        services.restore_bank_account(instance)


class InvoiceBookViewSet(CompanyChildViewSet):
    queryset = InvoiceBook.all_objects.select_related("company", "property")
    serializer_class = InvoiceBookSerializer
    search_fields = ["name", "property__name"]
    ordering_fields = ["name", "start_number", "is_active"]
    ordering = ["start_number", "id"]

    def save_record(self, instance) -> None:
        services.save_invoice_book(instance)

    def perform_soft_delete(self, instance) -> None:
        services.delete_invoice_book(instance)

    def perform_restore(self, instance) -> None:
        services.restore_invoice_book(instance)


# --------------------------------------------------------------------------
# Hotels
# --------------------------------------------------------------------------
class PropertyViewSet(OptionsMixin, BaseModelViewSet):
    queryset = Property.all_objects.all()
    serializer_class = PropertySerializer
    permission_module = "properties"
    filterset_fields = ["is_active", "property_type"]
    search_fields = ["name", "name_latin", "city", "registration_number"]
    ordering_fields = ["name", "city", "stars", "is_active"]
    ordering = ["name", "id"]

    def scope_queryset(self, queryset):
        return queryset.filter(pk__in=accessible_properties(self.request.user))

    def save_record(self, instance) -> None:
        services.save_property(instance, actor=self.request.user)


class PropertyFilter(filters.FilterSet):
    property = filters.UUIDFilter(field_name="property__public_id")


class PropertyChildViewSet(BaseModelViewSet):
    permission_module = "properties"
    filterset_class = PropertyFilter

    def scope_queryset(self, queryset):
        return queryset.filter(property__in=accessible_properties(self.request.user))


class PropertyOperatorViewSet(PropertyChildViewSet):
    queryset = PropertyOperator.all_objects.select_related("property", "company")
    serializer_class = PropertyOperatorSerializer
    search_fields = ["company__name"]
    ordering_fields = ["activity", "valid_from", "valid_to"]
    ordering = ["activity", "-valid_from", "id"]

    def save_record(self, instance) -> None:
        services.save_operator(instance)

    def perform_soft_delete(self, instance) -> None:
        services.delete_operator(instance)

    def perform_restore(self, instance) -> None:
        services.restore_operator(instance)


class BuildingViewSet(PropertyChildViewSet):
    queryset = Building.all_objects.select_related("property")
    serializer_class = BuildingSerializer
    search_fields = ["name", "description"]
    ordering_fields = ["name"]
    ordering = ["name", "id"]

    def save_record(self, instance) -> None:
        services.save_building(instance)


class OutletViewSet(PropertyChildViewSet):
    queryset = Outlet.all_objects.select_related("property", "company")
    serializer_class = OutletSerializer
    search_fields = ["name", "company__name"]
    ordering_fields = ["name", "outlet_type", "is_active"]
    ordering = ["name", "id"]

    def save_record(self, instance) -> None:
        services.save_outlet(instance)


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------
class UserAccessView(APIView):
    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    permission_module = "users"

    def _response(self, user: User) -> Response:
        access = UserAccess.objects.filter(user=user).first()
        data = {
            "full_access": access.full_access if access else False,
            "employer": access.employer
            if access and access.employer_id and not access.employer.is_deleted
            else None,
            "companies": access.companies.all() if access else [],
            "properties": access.properties.all() if access else [],
        }
        return Response(UserAccessSerializer(data).data)

    @extend_schema(responses=UserAccessSerializer)
    def get(self, request, public_id):
        return self._response(get_object_or_404(User, public_id=public_id))

    @extend_schema(request=UserAccessSerializer, responses=UserAccessSerializer)
    def put(self, request, public_id):
        user = get_object_or_404(User, public_id=public_id)
        serializer = UserAccessSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        set_user_access(user, actor=request.user, request=request, **serializer.validated_data)
        return self._response(user)
