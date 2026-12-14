from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from apps.core.permission_registry import register_permissions


class OrganizationsConfig(AppConfig):
    name = "apps.organizations"
    label = "organizations"
    verbose_name = _("Companies and hotels")

    def ready(self) -> None:
        from apps.accounts.user_services import register_manage_check

        from .access import require_scope_covers

        register_permissions("companies", "view", "manage")
        register_permissions("properties", "view", "manage")
        register_manage_check(require_scope_covers)
