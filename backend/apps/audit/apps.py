from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from apps.core.permission_registry import register_permissions


class AuditConfig(AppConfig):
    name = "apps.audit"
    label = "audit"
    verbose_name = _("Audit")

    def ready(self) -> None:
        register_permissions("audit", "view")
