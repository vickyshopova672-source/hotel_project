"""Three ready policies for every hotel, and one for the conditions of every rate plan.

Nothing changes for the plans: their policies say what their own fields said until now.
"""

from django.db import migrations

ON_ARRIVAL = "Плащане на място"
READY = (
    {
        "name": ON_ARRIVAL,
        "translations": {"en": "Pay at the hotel"},
        "is_default": True,
        "steps": [{"days": 2, "kind": "nights", "value": 1}],
    },
    {
        "name": "Стандартна",
        "translations": {"en": "Standard"},
        "prepay_kind": "nights",
        "prepay_value": 1,
        "prepay_days_before": 7,
        "steps": [{"days": 7, "kind": "nights", "value": 1}],
    },
    {
        "name": "Невъзстановима",
        "translations": {"en": "Non-refundable"},
        "prepay_kind": "whole",
        "prepay_days_after": 1,
        "is_refundable": False,
        "no_show_kind": "whole",
        "no_show_value": 0,
    },
)


def conditions_of(plan) -> dict:
    if not plan.is_refundable:
        return {
            "name": "Невъзстановима, плащане на място",
            "translations": {"en": "Non-refundable, pay at the hotel"},
            "is_refundable": False,
            "no_show_kind": "whole",
            "no_show_value": 0,
        }
    days, whole = plan.free_cancellation_days, plan.late_penalty == "whole_stay"
    if days == 2 and not whole:
        return READY[0]
    until, until_en = (f"до {days} дни", f"until {days} days before") if days else ("до пристигането", "until arrival")
    kind, value = ("whole", 0) if whole else ("nights", 1)
    return {
        "name": f"Безплатен отказ {until}, после {'целият престой' if whole else 'първата нощувка'}",
        "translations": {"en": f"Free {until_en}, then the {'whole stay' if whole else 'first night'}"},
        "steps": [{"days": days, "kind": kind, "value": value}],
        "no_show_kind": kind,
        "no_show_value": value,
    }


def create_policies(apps, schema_editor):
    PaymentPolicy = apps.get_model("pricing", "PaymentPolicy")
    RatePlan = apps.get_model("pricing", "RatePlan")
    for hotel in apps.get_model("organizations", "Property").objects.all():
        policies = {}

        def policy(values):
            name = values["name"]
            if name not in policies:
                search_text = " ".join([name, *values["translations"].values()])
                policies[name] = PaymentPolicy.objects.create(property=hotel, search_text=search_text, **values)
            return policies[name]

        for values in READY:
            policy(values)
        for plan in RatePlan.objects.filter(property=hotel):
            own = policy(conditions_of(plan))
            if not own.is_default:  # else it follows the hotel
                RatePlan.objects.filter(pk=plan.pk).update(policy=own)


class Migration(migrations.Migration):
    dependencies = [("pricing", "0004_payment_policy")]

    operations = [migrations.RunPython(create_policies, migrations.RunPython.noop)]
