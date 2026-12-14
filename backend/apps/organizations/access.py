"""For which companies and hotels a user may work.

The rules against privilege escalation from ``accounts.user_services`` apply here too:
nobody can give access they do not have, or manage a user whose access is wider.
"""

from dataclasses import dataclass, field

from django.db import transaction
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.accounts.user_services import require_can_manage, require_not_self
from apps.audit.models import AuditEventType
from apps.audit.services import record_event
from apps.core.exceptions import ForbiddenError
from apps.core.models import SoftDeleteQuerySet

from .models import Company, Property, UserAccess


@dataclass(frozen=True)
class Scope:
    full: bool = False
    company_ids: frozenset[int] = field(default_factory=frozenset)
    property_ids: frozenset[int] = field(default_factory=frozenset)

    def covers(self, other: "Scope") -> bool:
        if self.full:
            return True
        return (
            not other.full
            and other.company_ids <= self.company_ids
            and other.property_ids <= self.property_ids
        )


def scope_of(user: User) -> Scope:
    if user.is_superadmin:
        return Scope(full=True)
    access = UserAccess.objects.filter(user=user).first()
    if access is None:
        return Scope()
    companies = set(access.companies.values_list("pk", flat=True))
    if access.employer_id:
        companies.add(access.employer_id)
    return Scope(
        full=access.full_access,
        company_ids=frozenset(companies),
        property_ids=frozenset(access.properties.values_list("pk", flat=True)),
    )


def accessible_companies(user: User) -> SoftDeleteQuerySet:
    """Includes deleted companies; add ``.alive()`` where they do not belong."""
    scope = scope_of(user)
    queryset = Company.all_objects.all()
    return queryset if scope.full else queryset.filter(pk__in=scope.company_ids)


def accessible_properties(user: User) -> SoftDeleteQuerySet:
    """Includes deleted hotels; add ``.alive()`` where they do not belong."""
    scope = scope_of(user)
    queryset = Property.all_objects.all()
    return queryset if scope.full else queryset.filter(pk__in=scope.property_ids)


def require_full_access(user: User) -> None:
    """For creating companies and hotels: a limited user would not even see the new one."""
    if not scope_of(user).full:
        raise ForbiddenError(
            _("Only users with access to all companies and hotels can do this."),
            code="full_access_required",
        )


def require_scope_covers(actor: User, target: User) -> None:
    """Registered in accounts as a rule for managing users."""
    if not scope_of(actor).covers(scope_of(target)):
        _refuse()


def _refuse() -> None:
    raise ForbiddenError(
        _("You cannot manage access to companies and hotels that you do not have yourself."),
        code="insufficient_access",
    )


def _describe(access: UserAccess) -> dict:
    """Readable state for the audit log."""
    return {
        "full_access": access.full_access,
        "employer": access.employer.name if access.employer else None,
        "companies": sorted(c.name for c in access.companies.all()),
        "properties": sorted(p.name for p in access.properties.all()),
    }


@transaction.atomic
def set_user_access(
    user: User,
    *,
    actor: User,
    full_access: bool,
    employer: Company | None,
    companies: list[Company],
    properties: list[Property],
    request=None,
) -> UserAccess:
    user = User.objects.select_for_update().get(pk=user.pk)
    require_not_self(actor, user)
    require_can_manage(actor, user)
    wanted = Scope(
        full=full_access,
        company_ids=frozenset(c.pk for c in [*companies, *([employer] if employer else [])]),
        property_ids=frozenset(p.pk for p in properties),
    )
    if not scope_of(actor).covers(wanted):
        _refuse()

    access, _created = UserAccess.objects.get_or_create(user=user)
    before = _describe(access)
    access.full_access = full_access
    access.employer = employer
    access.save()
    access.companies.set([c for c in companies if c != employer])
    access.properties.set(properties)

    after = _describe(access)
    if before != after:
        changes = {name: value for name, value in after.items() if value != before[name]}
        record_event(
            AuditEventType.USER_ACCESS_CHANGED,
            request=request,
            actor=actor,
            target=user,
            data={"user": user.email, **changes},
        )
    return access
