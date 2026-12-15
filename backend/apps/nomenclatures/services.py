"""Business rules for nomenclatures. ``save_*`` validate an instance with its new values already set."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.core.services import ensure_unique, restore, save_record

from .models import AgeGroup, Nomenclature, VatCategory, VatRate


def save_nomenclature(record: Nomenclature) -> None:
    for field in ("name", "code", "alpha3"):
        if hasattr(record, field):
            ensure_unique(type(record), field, getattr(record, field), exclude_pk=record.pk)
    save_record(record)


# --------------------------------------------------------------------------
# VAT
# --------------------------------------------------------------------------
@transaction.atomic
def save_vat_category(category: VatCategory) -> None:
    for flag in ("is_accommodation", "is_penalty"):
        if not getattr(category, flag):
            continue
        for other in VatCategory.objects.select_for_update().filter(**{flag: True}).exclude(pk=category.pk):
            setattr(other, flag, False)
            save_record(other)
    save_nomenclature(category)


def save_vat_rate(rate: VatRate) -> None:
    taken = VatRate.objects.filter(category=rate.category_id, valid_from=rate.valid_from)
    if taken.exclude(pk=rate.pk).exists():
        raise ValidationError({"valid_from": _("There is already a rate from this date.")})
    save_record(rate)


# --------------------------------------------------------------------------
# Age groups: every age belongs to at most one active group
# --------------------------------------------------------------------------
def _check_age_overlap(group: AgeGroup) -> None:
    if not group.is_active:
        return
    # All rows are locked, so that two simultaneous changes cannot both pass.
    for other in AgeGroup.objects.select_for_update().filter(is_active=True).exclude(pk=group.pk):
        starts_before_end = group.to_age is None or other.from_age <= group.to_age
        ends_after_start = other.to_age is None or other.to_age >= group.from_age
        if starts_before_end and ends_after_start:
            raise ValidationError(
                {"from_age": _("The ages overlap with the group “%(name)s”.") % {"name": other.name}}
            )


@transaction.atomic
def save_age_group(group: AgeGroup) -> None:
    if group.to_age is not None and group.to_age < group.from_age:
        raise ValidationError({"to_age": _("The end age is before the start age.")})
    _check_age_overlap(group)
    save_nomenclature(group)


@transaction.atomic
def restore_age_group(group: AgeGroup) -> None:
    _check_age_overlap(group)
    restore(group)
