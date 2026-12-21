from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class BookingConfig(AppConfig):
    name = "apps.booking"
    label = "booking"
    verbose_name = _("Booking page")

    def ready(self) -> None:
        from apps.reservations.services import on_confirmed

        from .emails import tell_guest_confirmed

        on_confirmed(tell_guest_confirmed)
