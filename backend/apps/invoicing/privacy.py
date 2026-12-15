"""Personal data in the invoices: see ``apps.parties.privacy``."""

from django.utils.translation import gettext as _

from apps.core.exceptions import ConflictError
from apps.parties.models import Client

from .models import Invoice, State


class InvoiceData:
    name = "invoices"

    def check_can_erase(self, client: Client) -> None:
        if Invoice.objects.filter(client=client, state=State.DRAFT).exists():
            raise ConflictError(
                _("The client has an invoice that is not issued yet. Issue or delete it first."),
                code="client_has_drafts",
            )

    def erase(self, client: Client) -> None:
        """Nothing: the accounting and tax laws require issued documents to be kept unchanged.

        GDPR art. 17 (3) (b).
        """

    def export(self, client: Client) -> list[dict]:
        return [
            {
                "document": invoice.kind,
                "number": invoice.full_number,
                "issued_on": invoice.issued_on.isoformat(),
                "company": invoice.supplier["name"],
                "recipient": invoice.recipient,
                "total": str(invoice.total),
            }
            for invoice in Invoice.all_objects.filter(client=client).exclude(state=State.DRAFT)
        ]
