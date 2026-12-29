"""``hold_until`` now also gives up confirmed reservations. Clear what an old inquiry has left there."""

from django.db import migrations
from django.db.models import Exists, OuterRef


def clear_old_terms(apps, schema_editor):
    ReservedRoom = apps.get_model("reservations", "ReservedRoom")
    inquiries = ReservedRoom.objects.filter(reservation=OuterRef("pk"), status="inquiry")
    Reservation = apps.get_model("reservations", "Reservation")
    left = Reservation.objects.filter(~Exists(inquiries), hold_until__isnull=False).values_list("pk", flat=True)
    Reservation.objects.filter(pk__in=list(left)).update(hold_until=None)


class Migration(migrations.Migration):
    dependencies = [("reservations", "0006_release_unpaid")]

    operations = [migrations.RunPython(clear_old_terms, migrations.RunPython.noop)]
