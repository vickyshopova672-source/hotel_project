from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from django_filters import rest_framework as filters
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.viewsets import GenericViewSet, ViewSet

from apps.core.api.permissions import ModulePermission
from apps.core.exceptions import ConflictError
from apps.esti import services
from apps.esti.models import EstiFile, EstiHotel
from apps.organizations.access import accessible_properties

from .serializers import EstiFileSerializer, EstiSettingsSerializer, EstiStateSerializer

RIGHT = "guests.esti"
UUID = "[0-9a-f-]{36}"
PERMISSIONS = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]


@extend_schema(parameters=[OpenApiParameter("public_id", OpenApiTypes.UUID, OpenApiParameter.PATH)])
class EstiHotelViewSet(ViewSet):
    """What a hotel has to submit to ESTI. ``public_id`` is that of the hotel."""

    permission_classes = PERMISSIONS
    action_permissions = dict.fromkeys(["retrieve", "partial_update", "create_file"], RIGHT)
    lookup_field = "public_id"
    lookup_value_regex = UUID

    def _hotel(self):
        hotels = accessible_properties(self.request.user).alive()
        return get_object_or_404(hotels, public_id=self.kwargs["public_id"])

    def _state(self, hotel) -> Response:
        settings = EstiHotel.objects.select_related("property").filter(property=hotel).first()
        waiting = services.waiting_file(hotel)
        changes = services.find_changes(settings) if settings and not waiting else []
        state = {"settings": settings, "waiting": waiting, "changes": changes}
        return Response(EstiStateSerializer(state).data)

    @extend_schema(responses=EstiStateSerializer)
    def retrieve(self, request, public_id):
        return self._state(self._hotel())

    @extend_schema(request=EstiSettingsSerializer, responses=EstiStateSerializer)
    @transaction.atomic
    def partial_update(self, request, public_id):
        hotel = self._hotel()
        settings = EstiHotel.objects.select_for_update().filter(property=hotel).first()
        serializer = EstiSettingsSerializer(settings, data=request.data, partial=settings is not None)
        serializer.is_valid(raise_exception=True)
        serializer.save(property=hotel)
        return self._state(hotel)

    @extend_schema(request=None, responses={201: EstiFileSerializer})
    @action(detail=True, methods=["post"], url_path="create-file")
    def create_file(self, request, public_id):
        settings = EstiHotel.objects.select_related("property").filter(property=self._hotel()).first()
        if settings is None:
            raise ConflictError(_("First enter the ESTI settings of the hotel."), code="esti_not_set_up")
        file = services.create_file(settings)
        return Response(EstiFileSerializer(file).data, status=status.HTTP_201_CREATED)


class EstiFileFilter(filters.FilterSet):
    property = filters.UUIDFilter(field_name="property__public_id")


class EstiFileViewSet(mixins.ListModelMixin, GenericViewSet):
    """The files made so far."""

    queryset = EstiFile.objects.select_related("created_by", "property")
    serializer_class = EstiFileSerializer
    permission_classes = PERMISSIONS
    action_permissions = dict.fromkeys(["list", "download", "accept", "reject"], RIGHT)
    lookup_field = "public_id"
    lookup_value_regex = UUID
    filterset_class = EstiFileFilter

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return super().get_queryset()
        return super().get_queryset().filter(property__in=accessible_properties(self.request.user))

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def download(self, request, *args, **kwargs):
        file = self.get_object()
        response = HttpResponse(
            services.file_content(file, request=request), content_type="text/csv; charset=utf-8"
        )
        name = f"ESTI_{timezone.localtime(file.created_at):%Y-%m-%d_%H%M}.csv"
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["Cache-Control"] = "private, no-store"
        return response

    @extend_schema(request=None)
    @action(detail=True, methods=["post"])
    def accept(self, request, *args, **kwargs):
        return Response(self.get_serializer(services.accept(self.get_object())).data)

    @extend_schema(request=None)
    @action(detail=True, methods=["post"])
    def reject(self, request, *args, **kwargs):
        return Response(self.get_serializer(services.reject(self.get_object())).data)
