"""The second step of the login: a code from an application on the phone (TOTP, RFC 6238).

Any such application works: Google Authenticator, Microsoft Authenticator, Aegis and others.
Nothing is sent to other companies. For a lost phone there are one-time recovery codes; an
administrator can also remove the second step of a colleague.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from reportlab.graphics import renderSVG
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing

from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.encryption import blind_index
from apps.core.exceptions import ConflictError, DomainError

from .models import TwoFactorDevice, TwoFactorRecoveryCode, User

# What the applications expect: they ignore other values.
STEP_SECONDS = 30
DIGITS = 6
# The clock of the phone may be one step behind or ahead.
TOLERANCE = 1
RECOVERY_CODES = 10
ISSUER = "Hotel system"
QR_SIZE = 200


def _wrong_code() -> DomainError:
    return DomainError(_("The code is wrong or has expired."), code="invalid_two_factor_code")


# --------------------------------------------------------------------------
# Codes
# --------------------------------------------------------------------------
def current_step() -> int:
    return int(time.time()) // STEP_SECONDS


def code_for(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def _check_app_code(device: TwoFactorDevice, code: str) -> bool:
    """A code works once: whoever saw it being typed cannot use it again."""
    now = current_step()
    for step in range(now - TOLERANCE, now + TOLERANCE + 1):
        if step > device.last_step and hmac.compare_digest(code_for(device.secret, step), code):
            device.last_step = step
            device.save(update_fields=["last_step"])
            return True
    return False


def _normalize(code: str) -> str:
    return "".join(character for character in code if character.isalnum()).lower()


def _hash_recovery_code(code: str) -> str:
    """With the key of the server: a copy of the database is not enough to guess them."""
    return blind_index(f"two-factor:{code}")


def _use_recovery_code(device: TwoFactorDevice, code: str) -> bool:
    found = device.recovery_codes.filter(code_hash=_hash_recovery_code(code), used_at=None)
    return found.update(used_at=timezone.now()) == 1


@transaction.atomic
def check_code(user: User, code: str) -> str | None:
    """``"app"`` or ``"recovery"``: which code it is. None: wrong."""
    device = TwoFactorDevice.objects.select_for_update().filter(user=user).exclude(confirmed_at=None).first()
    code = _normalize(code)
    if device is None or not code.isascii():
        return None
    if len(code) == DIGITS:
        return "app" if _check_app_code(device, code) else None
    return "recovery" if _use_recovery_code(device, code) else None


# --------------------------------------------------------------------------
# Turning it on and off
# --------------------------------------------------------------------------
def _qr_code(user: User, secret: str) -> str:
    label = quote(f"{ISSUER}:{user.email}")
    uri = f"otpauth://totp/{label}?{urlencode({'secret': secret, 'issuer': ISSUER}, quote_via=quote)}"
    drawing = Drawing(QR_SIZE, QR_SIZE)
    drawing.add(QrCodeWidget(uri, barWidth=QR_SIZE, barHeight=QR_SIZE))
    # Without smoothing there are no white lines between the squares, so it is easier to scan.
    return renderSVG.drawToString(drawing).replace("<svg ", '<svg shape-rendering="crispEdges" ', 1)


def _require_password(user: User, password: str) -> None:
    if not user.check_password(password):
        raise DomainError(_("The current password is not correct."), code="wrong_current_password")


@transaction.atomic
def start_setup(user: User, *, password: str) -> dict:
    """A new secret. It protects nothing until ``confirm`` proves that the phone has it."""
    _require_password(user, password)
    User.objects.select_for_update().get(pk=user.pk)
    devices = TwoFactorDevice.objects.filter(user=user)
    if devices.exclude(confirmed_at=None).exists():
        raise ConflictError(_("The two-step login is already on."), code="two_factor_already_on")
    devices.delete()
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    TwoFactorDevice.objects.create(user=user, secret=secret)
    return {"secret": secret, "qr_code": _qr_code(user, secret)}


def _new_recovery_codes(device: TwoFactorDevice) -> list[str]:
    """Shown once; only their hashes are kept."""
    device.recovery_codes.all().delete()
    codes = [secrets.token_hex(5) for _number in range(RECOVERY_CODES)]
    TwoFactorRecoveryCode.objects.bulk_create(
        TwoFactorRecoveryCode(device=device, code_hash=_hash_recovery_code(code)) for code in codes
    )
    return [f"{code[:5]}-{code[5:]}" for code in codes]


@transaction.atomic
def confirm(user: User, *, code: str, request=None) -> list[str]:
    device = TwoFactorDevice.objects.select_for_update().filter(user=user, confirmed_at=None).first()
    if device is None or not _check_app_code(device, _normalize(code)):
        raise _wrong_code()
    device.confirmed_at = timezone.now()
    device.save(update_fields=["confirmed_at"])
    record_event(AuditEventType.TWO_FACTOR_ENABLED, request=request, actor=user, target=user)
    return _new_recovery_codes(device)


def _require_both(user: User, password: str, code: str) -> None:
    _require_password(user, password)
    if check_code(user, code) is None:
        raise _wrong_code()


@transaction.atomic
def renew_recovery_codes(user: User, *, password: str, code: str) -> list[str]:
    _require_both(user, password, code)
    return _new_recovery_codes(TwoFactorDevice.objects.get(user=user))


@transaction.atomic
def turn_off(user: User, *, password: str, code: str, request=None) -> None:
    if settings.TWO_FACTOR_REQUIRED:
        raise ConflictError(_("The two-step login is required for everybody."), code="two_factor_is_required")
    _require_both(user, password, code)
    remove(user)
    record_event(AuditEventType.TWO_FACTOR_DISABLED, request=request, actor=user, target=user)


def remove(user: User) -> None:
    TwoFactorDevice.objects.filter(user=user).delete()


def recovery_codes_left(user: User) -> int:
    return TwoFactorRecoveryCode.objects.filter(device__user=user, used_at=None).count()
