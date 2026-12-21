"""System users.

There is exactly one *superadmin* - the owner of the installation. The
database guarantees it: ``superadmin_flag`` is either ``TRUE`` or ``NULL``
(a CHECK constraint) and is unique, and unique indexes allow many NULLs.
This works the same on MySQL and PostgreSQL.
"""

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

from apps.core.encryption import EncryptedTextField
from apps.core.exceptions import ProtectedError
from apps.core.models import (
    AllObjectsManager,
    AuthoredModel,
    BaseModel,
    PublicIdModel,
    SoftDeleteModel,
    SoftDeleteQuerySet,
    TimeStampedModel,
    unique_alive,
)
from apps.core.permission_registry import all_permissions


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


class UserManager(BaseUserManager.from_queryset(SoftDeleteQuerySet)):
    use_in_migrations = True

    def get_queryset(self) -> SoftDeleteQuerySet:
        return super().get_queryset().alive()

    def create_user(self, email: str, password: str | None = None, **extra) -> "User":
        if not email:
            raise ValueError("Email is required.")
        user = self.model(email=normalize_email(email), **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra) -> "User":
        """Create THE superadmin. Fails at database level if one already exists."""
        extra.update(is_staff=True, is_superuser=True, is_active=True, superadmin_flag=True)
        return self.create_user(email, password, **extra)

    def get_superadmin(self) -> "User | None":
        return self.filter(superadmin_flag=True).first()


class Role(BaseModel):
    """A named set of permission codes (see apps.core.permission_registry)."""

    name = models.CharField(_("name"), max_length=100)
    description = models.CharField(_("description"), max_length=500, blank=True)
    permissions = models.JSONField(_("permissions"), default=list, blank=True)

    class Meta:
        verbose_name = _("role")
        verbose_name_plural = _("roles")
        ordering = ["name"]
        constraints = [unique_alive("name", name="accounts_role_name_unique_alive")]

    def __str__(self) -> str:
        return self.name

    def check_can_soft_delete(self) -> None:
        count = self.users.count()
        if count:
            raise ProtectedError(
                _("The role is assigned to active users and cannot be deleted."),
                code="role_in_use",
                details={"users": count},
            )


class User(
    AbstractBaseUser, PermissionsMixin, PublicIdModel, TimeStampedModel, AuthoredModel, SoftDeleteModel
):
    email = models.EmailField(_("email"), max_length=254)
    first_name = models.CharField(_("first name"), max_length=100)
    last_name = models.CharField(_("last name"), max_length=100)
    phone = models.CharField(_("phone"), max_length=50, blank=True)
    language = models.CharField(
        _("language"), max_length=10, choices=settings.LANGUAGES, default=settings.LANGUAGE_CODE
    )

    roles = models.ManyToManyField(Role, verbose_name=_("roles"), related_name="users", blank=True)

    is_active = models.BooleanField(_("active"), default=True)
    is_staff = models.BooleanField(
        _("staff status"), default=False, help_text=_("Can log into the technical Django admin.")
    )
    superadmin_flag = models.BooleanField(_("superadmin"), null=True, default=None, editable=False)
    must_change_password = models.BooleanField(_("must change password"), default=False)
    password_changed_at = models.DateTimeField(
        _("password changed at"), null=True, blank=True, editable=False
    )
    failed_login_attempts = models.PositiveSmallIntegerField(
        _("failed login attempts"), default=0, editable=False
    )
    locked_until = models.DateTimeField(_("locked until"), null=True, blank=True, editable=False)

    objects = UserManager()
    all_objects = AllObjectsManager()

    # Secrets and high-frequency login bookkeeping are kept out of the change history;
    # logins and lockouts are recorded as audit events instead.
    history = HistoricalRecords(
        excluded_fields=["password", "last_login", "failed_login_attempts", "locked_until"]
    )

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["last_name", "first_name"]
        constraints = [
            unique_alive("email", name="accounts_user_email_unique_alive"),
            models.UniqueConstraint(fields=["superadmin_flag"], name="accounts_user_single_superadmin"),
            models.CheckConstraint(
                condition=Q(superadmin_flag__isnull=True) | Q(superadmin_flag=True),
                name="accounts_user_superadmin_flag_true_or_null",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_full_name()} <{self.email}>"

    @property
    def is_superadmin(self) -> bool:
        return self.superadmin_flag is True

    @property
    def has_two_factor(self) -> bool:
        device = getattr(self, "two_factor", None)  # there may be no record
        return device is not None and device.confirmed_at is not None

    @property
    def must_set_up_two_factor(self) -> bool:
        return settings.TWO_FACTOR_REQUIRED and not self.has_two_factor

    def get_full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self) -> str:
        return self.first_name

    @property
    def is_locked(self) -> bool:
        return self.locked_until is not None and self.locked_until > timezone.now()

    @cached_property
    def permission_codes(self) -> frozenset[str]:
        """Effective permissions: everything for the superadmin, else the union of the roles."""
        if not self.is_active:
            return frozenset()
        if self.is_superadmin:
            return all_permissions()
        granted = {code for role in self.roles.all() for code in role.permissions}
        return all_permissions() & granted

    def has_permission(self, code: str) -> bool:
        return code in self.permission_codes

    def set_password(self, raw_password: str | None) -> None:
        super().set_password(raw_password)
        self.password_changed_at = timezone.now()

    def check_can_soft_delete(self) -> None:
        if self.is_superadmin:
            raise ProtectedError(_("The superadmin cannot be deleted."), code="superadmin_protected")

    def clean(self) -> None:
        super().clean()
        self.email = normalize_email(self.email)

    def save(self, *args, **kwargs) -> None:
        self.email = normalize_email(self.email)
        super().save(*args, **kwargs)


class TwoFactorDevice(models.Model):
    """The application on the phone of a user that shows the codes. See ``two_factor.py``."""

    user = models.OneToOneField(User, models.CASCADE, related_name="two_factor")
    secret = EncryptedTextField()
    # Empty while it is being set up: then the login does not ask for a code.
    confirmed_at = models.DateTimeField(null=True, blank=True)
    # The time step of the last code that was used, so that no code works twice.
    last_step = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("two-step login")
        verbose_name_plural = _("two-step logins")

    def __str__(self) -> str:
        return f"Two-step login of {self.user_id}"


class TwoFactorRecoveryCode(models.Model):
    """For a lost phone. Each one works once; only the hash is stored."""

    device = models.ForeignKey(TwoFactorDevice, models.CASCADE, related_name="recovery_codes")
    code_hash = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("recovery code")
        verbose_name_plural = _("recovery codes")

    def __str__(self) -> str:
        return f"Recovery code {self.pk}"


class SuperadminRecoveryCode(models.Model):
    """One-time codes for resetting the superadmin's password.

    Rows are inserted directly in the database by a DBA with the scripts in
    ``docs/recovery/``. Only the SHA-256 hash of the code is stored, so reading
    the table (or a backup) never gives access. A code is valid once, for at
    most ``SUPERADMIN_RECOVERY_MAX_MINUTES`` after it was created.
    """

    code_hash = models.CharField(_("code hash (SHA-256, hex)"), max_length=64, unique=True)
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    expires_at = models.DateTimeField(_("expires at"))
    used_at = models.DateTimeField(_("used at"), null=True, blank=True)
    used_from_ip = models.GenericIPAddressField(_("used from IP"), null=True, blank=True)

    class Meta:
        db_table = "superadmin_recovery"
        verbose_name = _("superadmin recovery code")
        verbose_name_plural = _("superadmin recovery codes")

    def __str__(self) -> str:
        return f"Recovery code created {self.created_at:%Y-%m-%d %H:%M} UTC"
