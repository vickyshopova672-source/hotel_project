"""Reports: a list of those that the user may open, their contents, and the same as Excel."""

from django.http import HttpResponse
from django.utils.translation import get_language, override
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.viewsets import ViewSet

from apps.core.api.permissions import ANY_USER, ModulePermission
from apps.core.exceptions import ForbiddenError
from apps.reports.excel import to_excel
from apps.reports.registry import REPORTS, Report
from apps.reports.table import Query

from .serializers import ReportQuerySerializer, ReportSerializer, ReportTableSerializer

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NAME = OpenApiParameter("name", OpenApiTypes.STR, OpenApiParameter.PATH)


@extend_schema_view(
    list=extend_schema(responses=ReportSerializer(many=True)),
    retrieve=extend_schema(
        operation_id="reports_retrieve",
        parameters=[NAME, ReportQuerySerializer],
        responses=ReportTableSerializer(many=True),
    ),
    excel=extend_schema(
        parameters=[NAME, ReportQuerySerializer], responses={(200, XLSX): OpenApiTypes.BINARY}
    ),
)
class ReportViewSet(ViewSet):
    # Every report has a right of its own, checked in ``_open``.
    permission_classes = [*api_settings.DEFAULT_PERMISSION_CLASSES, ModulePermission]
    action_permissions = {"list": ANY_USER, "retrieve": ANY_USER, "excel": ANY_USER}
    lookup_field = "name"
    lookup_value_regex = "[a-z-]+"

    def list(self, request):
        allowed = [report for report in REPORTS.values() if request.user.has_permission(report.permission)]
        return Response(ReportSerializer(allowed, many=True).data)

    def _open(self, request, name: str) -> tuple[Report, Query]:
        report = REPORTS.get(name)
        if report is None:
            raise NotFound
        if not request.user.has_permission(report.permission):
            raise ForbiddenError(_("You are not allowed to open this report."))
        serializer = ReportQuerySerializer(
            data=request.query_params, context={"request": request, "report": report}
        )
        serializer.is_valid(raise_exception=True)
        return report, serializer.to_query(with_money=request.user.has_permission("reports.finance"))

    def retrieve(self, request, name: str):
        report, query = self._open(request, name)
        return Response(ReportTableSerializer(report.build(query), many=True).data)

    @action(detail=True, methods=["get"])
    def excel(self, request, name: str):
        report, query = self._open(request, name)
        with override(request.query_params.get("language") or get_language()):  # checked in ``_open``
            content = to_excel(report, query, report.build(query))
        response = HttpResponse(content, content_type=XLSX)
        filename = f"{report.name}-{query.start}-{query.end}.xlsx"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "private, no-store"
        return response
