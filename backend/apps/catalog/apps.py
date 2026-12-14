from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from apps.core.permission_registry import register_permissions


class CatalogConfig(AppConfig):
    name = "apps.catalog"
    label = "catalog"
    verbose_name = _("Services")

    def ready(self) -> None:
        # What a hotel offers and at what price. The shared list of services
        # belongs to the module "nomenclatures", like all shared lists.
        register_permissions("services", "view", "manage")
