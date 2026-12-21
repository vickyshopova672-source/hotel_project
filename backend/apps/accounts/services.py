"""Authentication and superadmin operations."""

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.core.mail import send_mail
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.exceptions import ConflictError, DomainError
from apps.core.http import get_client_ip

from . import two_factor
from .models import SuperadminRecoveryCode, User, normalize_email


class InvalidCredentials(DomainError):
    code = "invalid_credentials"
    http_status = 400


class TwoFactorRequired(DomainError):
    """The password is right; the login must be repeated together with a code."""

    code = "two_factor_required"
    http_status = 400


class InvalidRecoveryCode(DomainError):
    code = "invalid_recovery_code"
    http_status = 400


# --------------------------------------------------------------------------
# Login with lockout
# --------------------------------------------------------------------------
def _register_failed_login(user: User, request: HttpRequest | None) -> None:
    """Count a failed attempt; lock the account after LOGIN_MAX_ATTEMPTS."""
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.failed_login_attempts += 1
        just_locked = locked.failed_login_attempts >= settings.LOGIN_MAX_ATTEMPTS
        if just_locked:
            locked.locked_until = timezone.now() + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            locked.failed_login_attempts = 0
        User.objects.filter(pk=locked.pk).update(
            failed_login_attempts=locked.failed_login_attempts, locked_until=locked.locked_until
        )
    if just_locked:
        record_event(
            AuditEventType.ACCOUNT_LOCKED,
            request=request,
            actor=user,
            target=user,
            data={"minutes": settings.LOGIN_LOCKOUT_MINUTES},
        )


def login_user(request: HttpRequest, email: str, password: str, code: str = "") -> User:
    """Check credentials, lockout and the second step. Does not create the session (the API view does).

    The same error is returned for unknown e-mail, wrong password and locked
    account, so the response never reveals which accounts exist. A wrong ``code`` counts for the
    lockout like a wrong password, and the count starts again only after a complete login.
    """
    email = normalize_email(email)
    error = InvalidCredentials(_("Invalid e-mail or password, or the account is temporarily locked."))
    user = User.objects.filter(email=email).first()

    if user is not None and user.is_locked:
        record_event(
            AuditEventType.LOGIN_FAILED,
            request=request,
            actor=user,
            success=False,
            data={"reason": "locked"},
        )
        raise error

    authenticated = authenticate(request, username=email, password=password)
    if authenticated is None:
        if user is not None:
            _register_failed_login(user, request)
        record_event(
            AuditEventType.LOGIN_FAILED,
            request=request,
            actor=user,
            actor_email=email,
            success=False,
            data={"reason": "invalid_credentials"},
        )
        raise error

    used = _check_second_step(request, authenticated, code) if authenticated.has_two_factor else None
    if authenticated.failed_login_attempts or authenticated.locked_until:
        User.objects.filter(pk=authenticated.pk).update(failed_login_attempts=0, locked_until=None)
        authenticated.failed_login_attempts, authenticated.locked_until = 0, None
    record_event(
        AuditEventType.LOGIN_SUCCEEDED,
        request=request,
        actor=authenticated,
        data={"second_step": used} if used else {},
    )
    return authenticated


def _check_second_step(request: HttpRequest, user: User, code: str) -> str:
    if not code.strip():
        raise TwoFactorRequired(_("Enter the code from the application on your phone."))
    used = two_factor.check_code(user, code)
    if used is None:
        _register_failed_login(user, request)
        record_event(
            AuditEventType.LOGIN_FAILED,
            request=request,
            actor=user,
            success=False,
            data={"reason": "wrong_code"},
        )
        raise DomainError(_("The code is wrong or has expired."), code="invalid_two_factor_code")
    return used


# --------------------------------------------------------------------------
# Passwords
# --------------------------------------------------------------------------
def change_password(user: User, *, current_password: str, new_password: str, request=None) -> None:
    if not user.check_password(current_password):
        raise DomainError(_("The current password is not correct."), code="wrong_current_password")
    if current_password == new_password:
        raise DomainError(_("The new password must differ from the current one."), code="password_unchanged")
    password_validation.validate_password(new_password, user)

    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "password_changed_at", "must_change_password", "updated_at"])
    record_event(AuditEventType.PASSWORD_CHANGED, request=request, actor=user, target=user)


# --------------------------------------------------------------------------
# Superadmin
# --------------------------------------------------------------------------
def create_superadmin(
    *, email: str, first_name: str, last_name: str, password: str, must_change_password: bool = False
) -> User:
    if User.all_objects.filter(superadmin_flag=True).exists():
        raise ConflictError(_("A superadmin already exists."), code="superadmin_exists")
    candidate = User(email=normalize_email(email), first_name=first_name, last_name=last_name)
    password_validation.validate_password(password, candidate)

    with transaction.atomic():
        user = User.objects.create_superuser(
            email,
            password,
            first_name=first_name,
            last_name=last_name,
            must_change_password=must_change_password,
        )
        record_event(AuditEventType.SUPERADMIN_CREATED, actor=user, target=user)
    return user


def hash_recovery_code(code: str) -> str:
    """Codes are lowercase hex; the same hash is produced by the SQL scripts in docs/recovery/."""
    return hashlib.sha256(code.strip().lower().encode("utf-8")).hexdigest()


def issue_recovery_code(minutes: int = 30) -> str:
    """Create a recovery code from the server side (same effect as the DBA scripts)."""
    minutes = min(minutes, settings.SUPERADMIN_RECOVERY_MAX_MINUTES)
    code = secrets.token_hex(20)
    now = timezone.now()
    SuperadminRecoveryCode.objects.create(
        code_hash=hash_recovery_code(code), created_at=now, expires_at=now + timedelta(minutes=minutes)
    )
    return code


def recover_superadmin(request: HttpRequest | None, *, code: str, new_password: str) -> User:
    """Reset the superadmin's password with a one-time code issued by a DBA.

    Effects: new password, two-step login off, account active and unlocked, all existing sessions
    invalidated (the session hash depends on the password), every other unused
    code burned, an audit event and an e-mail to the superadmin.
    """
    now = timezone.now()
    max_lifetime = timedelta(minutes=settings.SUPERADMIN_RECOVERY_MAX_MINUTES)
    ip = get_client_ip(request)
    error = InvalidRecoveryCode(_("The recovery code is invalid or has expired."))

    with transaction.atomic():
        entry = (
            SuperadminRecoveryCode.objects.select_for_update()
            .filter(code_hash=hash_recovery_code(code), used_at__isnull=True)
            .first()
        )
        valid = (
            entry is not None
            and entry.created_at <= now < entry.expires_at
            and entry.expires_at - entry.created_at <= max_lifetime
            and now - entry.created_at <= max_lifetime
        )
        superadmin = User.all_objects.filter(superadmin_flag=True).first()
        if valid and superadmin is None:
            error = DomainError(
                _("There is no superadmin. Create one with the bootstrap_superadmin command."),
                code="superadmin_missing",
            )
            valid = False
        if valid:
            # Validate before burning the code, so a weak password does not waste it.
            password_validation.validate_password(new_password, superadmin)

    if not valid:
        record_event(AuditEventType.SUPERADMIN_RECOVERY_FAILED, request=request, actor=None, success=False)
        raise error

    with transaction.atomic():
        entry = SuperadminRecoveryCode.objects.select_for_update().get(pk=entry.pk)
        if entry.used_at is not None:  # used concurrently in the meantime
            raise error
        SuperadminRecoveryCode.objects.filter(used_at__isnull=True).update(used_at=now, used_from_ip=ip)

        superadmin = User.all_objects.select_for_update().get(pk=superadmin.pk)
        superadmin.set_password(new_password)
        superadmin.is_active = True
        superadmin.must_change_password = False
        superadmin.failed_login_attempts = 0
        superadmin.locked_until = None
        superadmin.deleted_at = None
        superadmin.deleted_by = None
        superadmin.deleted_marker = 0
        superadmin.save()
        two_factor.remove(superadmin)  # the phone may be what is lost
        record_event(
            AuditEventType.SUPERADMIN_RECOVERED, request=request, actor=superadmin, target=superadmin
        )

    _notify_superadmin_recovered(superadmin, ip)
    return superadmin


def _notify_superadmin_recovered(user: User, ip: str | None) -> None:
    send_mail(
        subject=_("Superadmin password was reset"),
        message=_(
            "The superadmin password of the hotel system was reset with a recovery code"
            " from IP address %(ip)s at %(time)s UTC. If this was not you, contact your administrator."
        )
        % {"ip": ip or "-", "time": timezone.now().strftime("%Y-%m-%d %H:%M")},
        from_email=None,
        recipient_list=[user.email],
        fail_silently=True,
    )
