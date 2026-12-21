"""Management of users and roles.

Rules that stop privilege escalation (they do not apply to the superadmin):

* nobody can grant a permission they do not have themselves;
* nobody can touch a user or a role that holds permissions they do not have;
* nobody manages their own account here (roles, active flag, deletion);
* the superadmin's account is managed only by the superadmin.

Other modules add their own rules with ``register_manage_check``.
"""

from collections.abc import Callable, Iterable

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.exceptions import ForbiddenError
from apps.core.permission_registry import all_permissions
from apps.core.services import conflict_on_duplicate, ensure_unique, restore, soft_delete

from . import two_factor
from .models import Role, User, normalize_email

USER_FIELDS = ("email", "first_name", "last_name", "phone", "language", "is_active")


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------
_manage_checks: list[Callable[[User, User], None]] = []


def register_manage_check(check: Callable[[User, User], None]) -> None:
    """``check(actor, target)`` raises ForbiddenError when actor may not manage target."""
    if check not in _manage_checks:
        _manage_checks.append(check)


def _codes(roles: Iterable[Role]) -> set[str]:
    return {code for role in roles for code in role.permissions}


def can_grant(actor: User, codes: Iterable[str]) -> bool:
    return actor.is_superadmin or set(codes) <= actor.permission_codes


def _require_can_grant(actor: User, codes: Iterable[str]) -> None:
    if not can_grant(actor, codes):
        raise ForbiddenError(
            _("You cannot manage permissions that you do not have yourself."),
            code="insufficient_privileges",
        )


def require_can_manage(actor: User, target: User) -> None:
    if target.is_superadmin and actor.pk != target.pk:
        raise ForbiddenError(_("Only the superadmin can change this account."), code="superadmin_protected")
    if actor.pk != target.pk:
        _require_can_grant(actor, _codes(target.roles.all()))
        for check in _manage_checks:
            check(actor, target)


def require_not_self(actor: User, target: User) -> None:
    if actor.pk == target.pk:
        raise ForbiddenError(_("You cannot do this to your own account."), code="cannot_change_self")


def _lock(user: User) -> User:
    return User.all_objects.select_for_update().get(pk=user.pk)


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------
def _set_roles(user: User, roles: list[Role], *, actor: User, request) -> None:
    before = {role.pk: role.name for role in user.roles.all()}
    after = {role.pk: role.name for role in roles}
    if before == after:
        return
    require_not_self(actor, user)
    _require_can_grant(actor, _codes(roles))
    user.roles.set(roles)
    record_event(
        AuditEventType.USER_ROLES_CHANGED,
        request=request,
        actor=actor,
        target=user,
        data={
            "user": user.email,
            "added": sorted(after[pk] for pk in after.keys() - before.keys()),
            "removed": sorted(before[pk] for pk in before.keys() - after.keys()),
        },
    )


@transaction.atomic
def create_user(*, actor: User, password: str, roles: list[Role], request=None, **fields) -> User:
    """The password is temporary: the user must change it at the first login."""
    fields["email"] = normalize_email(fields["email"])
    ensure_unique(User, "email", fields["email"])
    _validate_password(password, User(**fields))
    with conflict_on_duplicate():
        user = User.objects.create_user(password=password, must_change_password=True, **fields)
    _set_roles(user, roles, actor=actor, request=request)
    return user


@transaction.atomic
def update_user(user: User, *, actor: User, roles: list[Role] | None = None, request=None, **fields) -> User:
    user = _lock(user)
    require_can_manage(actor, user)
    if "email" in fields:
        fields["email"] = normalize_email(fields["email"])
        ensure_unique(User, "email", fields["email"], exclude_pk=user.pk)
    if fields.get("is_active", user.is_active) != user.is_active:
        require_not_self(actor, user)

    changed = [name for name in USER_FIELDS if name in fields and fields[name] != getattr(user, name)]
    for name in changed:
        setattr(user, name, fields[name])
    if changed:
        with conflict_on_duplicate():
            user.save(update_fields=[*changed, "updated_at"])
    if roles is not None:
        _set_roles(user, roles, actor=actor, request=request)
    return user


@transaction.atomic
def delete_user(user: User, *, actor: User) -> None:
    require_not_self(actor, user)
    require_can_manage(actor, user)
    soft_delete(user)


@transaction.atomic
def restore_user(user: User, *, actor: User) -> None:
    require_can_manage(actor, user)
    restore(user)


def _validate_password(password: str, user: User) -> None:
    try:
        password_validation.validate_password(password, user)
    except ValidationError as exc:
        raise ValidationError({"password": exc.messages}) from exc


@transaction.atomic
def reset_password(user: User, *, actor: User, password: str, request=None) -> None:
    """Set a temporary password. Ends the user's sessions and lifts a lockout."""
    require_not_self(actor, user)  # own password: change_password, which asks for the current one
    user = _lock(user)
    require_can_manage(actor, user)
    _validate_password(password, user)
    user.set_password(password)
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    user.save()
    record_event(
        AuditEventType.PASSWORD_RESET,
        request=request,
        actor=actor,
        target=user,
        data={"user": user.email},
    )


@transaction.atomic
def reset_two_factor(user: User, *, actor: User, request=None) -> None:
    """For a lost phone without recovery codes: the user logs in with the password and sets it up again."""
    user = _lock(user)
    require_not_self(actor, user)
    require_can_manage(actor, user)
    two_factor.remove(user)
    record_event(
        AuditEventType.TWO_FACTOR_RESET, request=request, actor=actor, target=user, data={"user": user.email}
    )


@transaction.atomic
def unlock_user(user: User, *, actor: User, request=None) -> None:
    require_can_manage(actor, user)
    User.objects.filter(pk=user.pk).update(failed_login_attempts=0, locked_until=None)
    record_event(
        AuditEventType.USER_UNLOCKED,
        request=request,
        actor=actor,
        target=user,
        data={"user": user.email},
    )


# --------------------------------------------------------------------------
# Roles
# --------------------------------------------------------------------------
def _clean_permissions(codes: Iterable[str]) -> list[str]:
    codes = set(codes)
    unknown = codes - all_permissions()
    if unknown:
        raise ValidationError(
            {"permissions": _("Unknown permissions: %(codes)s") % {"codes": ", ".join(sorted(unknown))}}
        )
    # Without "view" the module's screen cannot even be opened.
    codes |= {f"{code.rsplit('.', 1)[0]}.view" for code in codes} & all_permissions()
    return sorted(codes)


@transaction.atomic
def create_role(*, actor: User, name: str, description: str = "", permissions: list[str]) -> Role:
    permissions = _clean_permissions(permissions)
    _require_can_grant(actor, permissions)
    ensure_unique(Role, "name", name)
    with conflict_on_duplicate():
        return Role.objects.create(name=name, description=description, permissions=permissions)


@transaction.atomic
def update_role(
    role: Role, *, actor: User, permissions: list[str] | None = None, request=None, **fields
) -> Role:
    role = Role.objects.select_for_update().get(pk=role.pk)
    _require_can_grant(actor, role.permissions)
    if "name" in fields:
        ensure_unique(Role, "name", fields["name"], exclude_pk=role.pk)
    for name, value in fields.items():
        setattr(role, name, value)

    before = set(role.permissions)
    if permissions is not None:
        role.permissions = _clean_permissions(permissions)
        _require_can_grant(actor, role.permissions)
    with conflict_on_duplicate():
        role.save()

    after = set(role.permissions)
    if before != after:
        record_event(
            AuditEventType.ROLE_PERMISSIONS_CHANGED,
            request=request,
            actor=actor,
            target=role,
            data={
                "role": role.name,
                "added": sorted(after - before),
                "removed": sorted(before - after),
            },
        )
    return role


@transaction.atomic
def delete_role(role: Role, *, actor: User) -> None:
    _require_can_grant(actor, role.permissions)
    soft_delete(role)


@transaction.atomic
def restore_role(role: Role, *, actor: User) -> None:
    _require_can_grant(actor, role.permissions)
    restore(role)


def assignable_roles(actor: User) -> list[Role]:
    return [role for role in Role.objects.all() if can_grant(actor, role.permissions)]
