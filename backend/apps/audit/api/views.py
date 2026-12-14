from datetime import date, datetime, time, timedelta

from django.utils import timezone
from django_filters import rest_framework as filters
from rest_framework import serializers
from rest_framework.settings import api_settings
from rest_framework.viewsets import ReadOnlyModelViewSet

from apps.audit.models import AuditEvent, AuditEventType
from apps.core.api.permissions import ModulePermission


def _start_of_day(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


class AuditEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "occurred_at",
            "event_type",
            "success",
            "actor_email",
            "target_type",
            "target_id",
            "ip_address",
            "user_agent",
            "data",
        ]
        read_only_fields = fields


class AuditEventFilter(filters.FilterSet):
    event_type = filters.ChoiceFilter(choices=AuditEventType.choices)
    occurred_from = filters.DateFilter(method="filter_from")
    occurred_to = filters.DateFilter(method="filter_to")

    class Meta:
        model = AuditEvent
        fields = ["event_type", "success"]

    # Day boundaries are computed here, not with `__date` lookups: those need time zone
    # tables inside MySQL, which a default installation does not have.
    def filter_from(self, queryset, name, value):
        return queryset.filter(occurred_at__gte=_start_of_day(value))

    def filter_to(self, queryset, name, value):
        return queryset.filter(occurred_at__lt=_start_of_day(value + timedelta(days=1)))


class AuditEventViewSet(ReadOnlyModelViewSet):
    queryset = AuditEvent.objects.all()
    serializer_class = AuditEventSerializer
    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    permission_module = "audit"
    filterset_class = AuditEventFilter
    search_fields = ["actor_email", "ip_address"]
    ordering_fields = ["occurred_at"]
    ordering = ["-occurred_at", "-id"]
