"""The reservations that exist get a copy of the terms under which they were made."""

from django.db import migrations
from django.utils import timezone


def share(kind, value):
    return {"kind": kind, "value": value}


def record_terms(apps, schema_editor):
    ReservedRoom = apps.get_model("reservations", "ReservedRoom")
    Reservation = apps.get_model("reservations", "Reservation")
    PaymentPolicy = apps.get_model("pricing", "PaymentPolicy")
    for plan in apps.get_model("pricing", "RatePlan").objects.select_related("policy"):
        policy = plan.policy or PaymentPolicy.objects.get(property=plan.property_id, is_default=True)
        terms = {
            "prepay": share(policy.prepay_kind, policy.prepay_value),
            "days_after": policy.prepay_days_after,
            "days_before": policy.prepay_days_before,
            "is_refundable": policy.is_refundable,
            "steps": policy.steps,
            "no_show": share(policy.no_show_kind, policy.no_show_value),
        }
        ReservedRoom.objects.filter(rate_plan=plan).update(policy=policy, terms=terms)
    # The deposits until now were typed by hand and stay as they are.
    Reservation.objects.filter(deposit_amount__gt=0).update(deposit_manual=True)
    for reservation in Reservation.objects.filter(hold_until=None):
        day = timezone.localtime(reservation.created_at).date()
        Reservation.objects.filter(pk=reservation.pk).update(confirmed_on=day)


class Migration(migrations.Migration):
    dependencies = [("reservations", "0004_payment_policy"), ("pricing", "0005_ready_policies")]

    operations = [migrations.RunPython(record_terms, migrations.RunPython.noop)]
