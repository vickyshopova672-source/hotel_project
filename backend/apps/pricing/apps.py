from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from apps.core.permission_registry import register_permissions


class PricingConfig(AppConfig):
    name = "apps.pricing"
    label = "pricing"
    verbose_name = _("Room prices")

    def ready(self) -> None:
        from apps.organizations.services import on_property_created

        from .services import create_ready_policies

        register_permissions("prices", "view", "manage")
        on_property_created(create_ready_policies)
