"""Rules for clients and suppliers. ``save_*`` validate an instance with its new values already set."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.exceptions import ConflictError
from apps.core.history import record_history
from apps.core.services import ensure_unique, save_record
from apps.nomenclatures.models import Country, require_listed
from apps.organizations.services import check_account_numbers, check_company_numbers

from . import privacy
from .models import Client, ClientKind, Supplier, SupplierBankAccount

PERSON_FIELDS = ("first_name", "middle_name", "last_name", "citizenship")
COMPANY_FIELDS = ("company_name", "vat_number", "manager_name")


def _check_numbers(record: Client | Supplier) -> None:
    require_listed(Country, record, "country")
    check_company_numbers(record)
    if record.eik:
        ensure_unique(type(record), "eik", record.eik, exclude_pk=record.pk, country=record.country)
    else:
        record.eik = None


# --------------------------------------------------------------------------
# Clients
# --------------------------------------------------------------------------
def _require(client: Client, *fields: str) -> None:
    missing = {field: _("This field is required.") for field in fields if not getattr(client, field)}
    if missing:
        raise ValidationError(missing)


def _check_person(client: Client) -> None:
    _require(client, "first_name", "last_name")
    if client.birth_date and client.birth_date > timezone.localdate():
        raise ValidationError({"birth_date": _("The birth date is in the future.")})
    if client.citizenship:
        require_listed(Country, client, "citizenship")
    for field in COMPANY_FIELDS:
        setattr(client, field, "")
    client.eik = None


def _check_company(client: Client) -> None:
    _require(client, "company_name")
    if client.country == "BG":
        _require(client, "eik")  # no invoice to a Bulgarian company without it
    for field in PERSON_FIELDS:
        setattr(client, field, "")
    client.birth_date = None


def _update_consent(client: Client) -> None:
    if not client.marketing_consent:
        client.marketing_consent_at = None
        client.marketing_consent_source = ""
        return
    _require(client, "marketing_consent_source")
    if client.marketing_consent_at is None:
        client.marketing_consent_at = timezone.now()


def save_client(client: Client) -> None:
    if client.is_anonymized:
        raise ConflictError(_("The data of this client has been anonymized."), code="client_anonymized")
    if client.kind == ClientKind.PERSON:
        _check_person(client)
    else:
        _check_company(client)
    _check_numbers(client)
    _update_consent(client)
    save_record(client)


def _require_person(client: Client) -> None:
    if client.kind != ClientKind.PERSON:
        raise ConflictError(_("This is possible only for persons."), code="client_not_person")


@transaction.atomic
def anonymize_client(client: Client, *, request=None) -> None:
    """Irreversibly removes everything that identifies the person, also from the history.

    The record itself stays, because documents refer to it. The country and the
    citizenship stay for statistics: alone they identify nobody.
    """
    client = Client.all_objects.select_for_update().get(pk=client.pk)
    _require_person(client)
    if client.is_anonymized:
        raise ConflictError(_("The data of this client has been anonymized."), code="client_anonymized")
    privacy.check_can_erase(client)
    privacy.erase(client)
    texts = ("first_name", "middle_name", "last_name", "marketing_consent_source", "notes")
    for field in (*texts, "city", "postal_code", "address", "phone", "email", "website"):
        setattr(client, field, "")
    client.birth_date = None
    client.marketing_consent = False
    client.marketing_consent_at = None
    client.is_active = False
    client.anonymized_at = timezone.now()
    client.history.all().delete()
    save_record(client)
    # Without names: the log cannot be changed later.
    record_event(AuditEventType.CLIENT_ANONYMIZED, target=client, request=request)


@transaction.atomic
def export_client_data(client: Client, *, request=None) -> dict:
    """Everything we keep about the person, for a request under article 15 of GDPR."""
    _require_person(client)
    record_event(AuditEventType.CLIENT_DATA_EXPORTED, target=client, request=request)
    return {"client": client, "history": record_history(client), "related": privacy.export(client)}


# --------------------------------------------------------------------------
# Suppliers
# --------------------------------------------------------------------------
def save_supplier(supplier: Supplier) -> None:
    _check_numbers(supplier)
    save_record(supplier)


def save_supplier_account(account: SupplierBankAccount) -> None:
    check_account_numbers(account)
    ensure_unique(
        SupplierBankAccount, "iban", account.iban, exclude_pk=account.pk, supplier=account.supplier_id
    )
    save_record(account)
