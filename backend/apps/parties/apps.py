from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from apps.core.permission_registry import register_permissions


class PartiesConfig(AppConfig):
    name = "apps.parties"
    label = "parties"
    verbose_name = _("Clients and suppliers")

    def ready(self) -> None:
        # Separate modules: who buys supplies has no need to see data of guests.
        # "privacy" is for requests under GDPR: a copy of the data and anonymization.
        register_permissions("clients", "view", "manage", "privacy")
        register_permissions("suppliers", "view", "manage")
