"""API for clients and suppliers. Not limited by company or hotel: they are shared."""

from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.viewsets import BaseModelViewSet
from apps.nomenclatures.api.views import NomenclatureViewSet, documented
from apps.parties import services
from apps.parties.models import (
    Client,
    Supplier,
    SupplierBankAccount,
    SupplierCategory,
    SupplierContact,
)

from .serializers import (
    ClientDataExportSerializer,
    ClientSerializer,
    SupplierBankAccountSerializer,
    SupplierCategorySerializer,
    SupplierContactSerializer,
    SupplierSerializer,
)


class ClientViewSet(BaseModelViewSet):
    queryset = Client.all_objects.all()
    serializer_class = ClientSerializer
    permission_module = "clients"
    action_permissions = {"anonymize": "clients.privacy", "export_data": "clients.privacy"}
    filterset_fields = ["kind", "is_active", "marketing_consent"]
    search_fields = ["display_name", "email", "phone", "eik", "vat_number", "city"]
    ordering_fields = ["display_name", "kind", "city", "is_active"]
    ordering = ["display_name", "id"]

    # A deleted client still has personal data.
    _actions_on_deleted = BaseModelViewSet._actions_on_deleted | {"anonymize", "export_data"}

    def save_record(self, instance) -> None:
        services.save_client(instance)

    @extend_schema(request=None, responses={200: ClientSerializer})
    @action(detail=True, methods=["post"])
    def anonymize(self, request, *args, **kwargs):
        """Irreversibly removes the personal data, also from the history."""
        services.anonymize_client(self.get_object(), request=request)
        return Response(self.get_serializer(self.get_object()).data)

    @extend_schema(request=None, responses={200: ClientDataExportSerializer})
    @action(detail=True, methods=["post"], url_path="export-data")
    def export_data(self, request, *args, **kwargs):
        """Everything we keep about the person. POST, because it is written in the log."""
        data = services.export_client_data(self.get_object(), request=request)
        return Response(ClientDataExportSerializer(data, context=self.get_serializer_context()).data)


@documented
class SupplierCategoryViewSet(NomenclatureViewSet):
    queryset = SupplierCategory.all_objects.all()
    serializer_class = SupplierCategorySerializer


class SupplierFilter(filters.FilterSet):
    category = filters.UUIDFilter(field_name="category__public_id")

    class Meta:
        model = Supplier
        fields = ["is_active"]


class SupplierViewSet(BaseModelViewSet):
    queryset = Supplier.all_objects.select_related("category")
    serializer_class = SupplierSerializer
    permission_module = "suppliers"
    filterset_class = SupplierFilter
    search_fields = ["name", "eik", "vat_number", "city", "email", "phone", "contacts__name"]
    ordering_fields = ["name", "eik", "city", "category__name", "is_active"]
    ordering = ["name", "id"]

    def save_record(self, instance) -> None:
        services.save_supplier(instance)


class SupplierPartFilter(filters.FilterSet):
    supplier = filters.UUIDFilter(field_name="supplier__public_id")


class SupplierContactViewSet(BaseModelViewSet):
    queryset = SupplierContact.all_objects.select_related("supplier")
    serializer_class = SupplierContactSerializer
    permission_module = "suppliers"
    filterset_class = SupplierPartFilter
    search_fields = ["name", "position", "phone", "email"]
    ordering_fields = ["name", "position"]
    ordering = ["name", "id"]


class SupplierBankAccountViewSet(BaseModelViewSet):
    queryset = SupplierBankAccount.all_objects.select_related("supplier")
    serializer_class = SupplierBankAccountSerializer
    permission_module = "suppliers"
    filterset_class = SupplierPartFilter
    search_fields = ["bank_name", "iban"]
    ordering_fields = ["bank_name", "currency"]
    ordering = ["bank_name", "id"]

    def save_record(self, instance) -> None:
        services.save_supplier_account(instance)
