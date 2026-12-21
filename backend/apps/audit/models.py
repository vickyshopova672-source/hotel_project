"""Business and security events (who logged in, who recovered the superadmin, ...).

Field-level changes of records are stored separately by django-simple-history.
Audit events are append-only: the application never updates or deletes them.
"""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.exceptions import HardDeleteForbidden


class AuditEventType(models.TextChoices):
    LOGIN_SUCCEEDED = "auth.login_succeeded", _("Login succeeded")
    LOGIN_FAILED = "auth.login_failed", _("Login failed")
    LOGOUT = "auth.logout", _("Logout")
    ACCOUNT_LOCKED = "auth.account_locked", _("Account locked")
    PASSWORD_CHANGED = "auth.password_changed", _("Password changed")
    TWO_FACTOR_ENABLED = "auth.two_factor_enabled", _("Two-step login turned on")
    TWO_FACTOR_DISABLED = "auth.two_factor_disabled", _("Two-step login turned off")
    PASSWORD_RESET = "users.password_reset", _("Password reset by an administrator")
    TWO_FACTOR_RESET = "users.two_factor_reset", _("Two-step login removed by an administrator")
    USER_UNLOCKED = "users.unlocked", _("User unlocked")
    USER_ROLES_CHANGED = "users.roles_changed", _("User roles changed")
    USER_ACCESS_CHANGED = "users.access_changed", _("User companies and hotels changed")
    ROLE_PERMISSIONS_CHANGED = "roles.permissions_changed", _("Role permissions changed")
    CLIENT_ANONYMIZED = "clients.anonymized", _("Client anonymized")
    CLIENT_DATA_EXPORTED = "clients.data_exported", _("Client data exported")
    GUEST_DOCUMENTS_VIEWED = "guests.documents_viewed", _("Personal number and document of a guest viewed")
    GUESTS_ANONYMIZED = "guests.anonymized", _("Old guests anonymized")
    ESTI_FILE_DOWNLOADED = "guests.esti_file_downloaded", _("File for ESTI downloaded")
    INVOICE_ISSUED = "invoices.issued", _("Invoice or note issued")
    INVOICE_CANCELLED = "invoices.cancelled", _("Invoice or note cancelled")
    TRIAL_DATA_CLEARED = "system.trial_data_cleared", _("Trial data cleared")
    SUPERADMIN_CREATED = "superadmin.created", _("Superadmin created")
    SUPERADMIN_RECOVERED = "superadmin.recovered", _("Superadmin recovered")
    SUPERADMIN_RECOVERY_FAILED = "superadmin.recovery_failed", _("Superadmin recovery failed")


class AuditEventQuerySet(models.QuerySet):
    def delete(self):
        raise HardDeleteForbidden("Audit events cannot be deleted.")

    def update(self, **kwargs):
        raise HardDeleteForbidden("Audit events cannot be changed.")


class AuditEvent(models.Model):
    occurred_at = models.DateTimeField(_("occurred at"), auto_now_add=True, db_index=True)
    event_type = models.CharField(_("event"), max_length=64, choices=AuditEventType.choices, db_index=True)
    success = models.BooleanField(_("success"), default=True)

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("user"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    # Snapshot: stays readable even if the user's e-mail changes later,
    # and records the e-mail typed in a failed login of a non-existing user.
    actor_email = models.CharField(_("user e-mail"), max_length=254, blank=True)

    target_type = models.CharField(_("target type"), max_length=100, blank=True)
    target_id = models.CharField(_("target id"), max_length=64, blank=True)

    ip_address = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    user_agent = models.CharField(_("user agent"), max_length=500, blank=True)
    data = models.JSONField(_("data"), default=dict, blank=True)

    objects = AuditEventQuerySet.as_manager()

    class Meta:
        verbose_name = _("audit event")
        verbose_name_plural = _("audit events")
        ordering = ["-occurred_at", "-id"]
        indexes = [models.Index(fields=["target_type", "target_id"], name="audit_target_idx")]

    def __str__(self) -> str:
        return f"{self.occurred_at:%Y-%m-%d %H:%M:%S} {self.event_type} {self.actor_email}"

    def save(self, *args, **kwargs) -> None:
        if self.pk is not None:
            raise HardDeleteForbidden("Audit events cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise HardDeleteForbidden("Audit events cannot be deleted.")
