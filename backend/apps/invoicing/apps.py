from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from apps.core.permission_registry import register_permissions


class InvoicingConfig(AppConfig):
    name = "apps.invoicing"
    label = "invoicing"
    verbose_name = _("Invoices")

    def ready(self) -> None:
        # "manage": drafts. "issue": gives a number, after which nothing changes. "cancel": of issued ones.
        register_permissions("invoices", "view", "manage", "issue", "cancel")

        from apps.parties.privacy import register_personal_data

        from .privacy import InvoiceData

        register_personal_data(InvoiceData())
