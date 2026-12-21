from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class EstiConfig(AppConfig):
    name = "apps.esti"
    label = "esti"
    verbose_name = _("ESTI")

    def ready(self) -> None:
        from apps.reservations.retention import on_guests_anonymized

        from .services import forget

        on_guests_anonymized(forget)
