from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from apps.core.permission_registry import register_permissions


class ReservationsConfig(AppConfig):
    name = "apps.reservations"
    label = "reservations"
    verbose_name = _("Reservations")

    def ready(self) -> None:
        # "price": to agree on a price different from the calculated one.
        register_permissions("reservations", "view", "manage", "price")
        # The register of guests. "documents": to see whole personal numbers and document numbers.
        # "esti": to submit the guests to the state register.
        register_permissions("guests", "view", "manage", "documents", "esti")

        from apps.parties.privacy import register_personal_data

        from .privacy import ReservationData

        register_personal_data(ReservationData())
