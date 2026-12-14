from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from apps.core.permission_registry import register_permissions


class NomenclaturesConfig(AppConfig):
    name = "apps.nomenclatures"
    label = "nomenclatures"
    verbose_name = _("Nomenclatures")

    def ready(self) -> None:
        register_permissions("nomenclatures", "view", "manage")
