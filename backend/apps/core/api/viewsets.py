"""Base class for the CRUD API of every module."""

from django.db import transaction
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.viewsets import GenericViewSet

from apps.core.history import record_history
from apps.core.services import restore, save_record, soft_delete

from .permissions import ModulePermission
from .serializers import HistoryEntrySerializer


class BaseModelViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    GenericViewSet,
):
    """List / create / read / update / soft delete / restore / history.

    Subclasses set ``queryset`` (from ``Model.all_objects``), ``serializer_class``,
    ``permission_module`` and ``search_fields``. Business rules go in services,
    called from ``save_record`` and the ``perform_*`` methods. ``scope_queryset``
    limits the records to those the user may work with.

    Deleted records are visible only to users with ``<module>.manage``;
    ``?deleted=true`` lists only them.
    """

    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    lookup_field = "public_id"
    lookup_value_regex = "[0-9a-f-]{36}"
    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    permission_module: str = ""

    # Actions that may address a deleted record.
    _actions_on_deleted = {"retrieve", "restore", "history"}

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return queryset
        queryset = self.scope_queryset(queryset)
        may_see_deleted = self.request.user.has_permission(f"{self.permission_module}.manage")
        if self.action == "list" and self.request.query_params.get("deleted") == "true":
            return queryset.deleted() if may_see_deleted else queryset.none()
        if self.action in self._actions_on_deleted and may_see_deleted:
            return queryset
        return queryset.alive()

    @extend_schema(parameters=[OpenApiParameter("deleted", bool, description="List only deleted records.")])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def scope_queryset(self, queryset):
        return queryset

    def save_record(self, instance) -> None:
        """Validate and save ``instance``, which already has the new values."""
        save_record(instance)

    def _split_many_to_many(self, serializer) -> tuple[dict, dict]:
        """Many-to-many values can be stored only after the record itself."""
        names = {field.name for field in serializer.Meta.model._meta.many_to_many}
        values = serializer.validated_data
        return (
            {name: value for name, value in values.items() if name not in names},
            {name: value for name, value in values.items() if name in names},
        )

    @transaction.atomic
    def perform_create(self, serializer) -> None:
        values, many_to_many = self._split_many_to_many(serializer)
        instance = serializer.Meta.model(**values)
        self.save_record(instance)
        for name, related in many_to_many.items():
            getattr(instance, name).set(related)
        serializer.instance = instance

    @transaction.atomic
    def perform_update(self, serializer) -> None:
        # Locked and re-read, so that simultaneous changes of other fields are not lost.
        model = type(serializer.instance)
        instance = model.objects.select_for_update().get(pk=serializer.instance.pk)
        values, many_to_many = self._split_many_to_many(serializer)
        for name, value in values.items():
            setattr(instance, name, value)
        self.save_record(instance)
        for name, related in many_to_many.items():
            getattr(instance, name).set(related)
        serializer.instance = instance

    def perform_soft_delete(self, instance) -> None:
        soft_delete(instance)

    def perform_restore(self, instance) -> None:
        restore(instance)

    @extend_schema(responses={204: None})
    def destroy(self, request, *args, **kwargs):
        self.perform_soft_delete(self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None)
    @action(detail=True, methods=["post"])
    def restore(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_restore(instance)
        return Response(self.get_serializer(instance).data)

    @extend_schema(responses={200: HistoryEntrySerializer(many=True)}, filters=False)
    @action(detail=True, methods=["get"], pagination_class=None, filter_backends=[])
    def history(self, request, *args, **kwargs):
        return Response(HistoryEntrySerializer(record_history(self.get_object()), many=True).data)
