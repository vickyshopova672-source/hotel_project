"""Clear the reservations, guests, invoices and clients entered while trying out the system.

    python manage.py clear_trial_data                          only shows what it would delete
    python manage.py clear_trial_data --database hotel         deletes it; it cannot be undone
    python manage.py clear_trial_data --database hotel --keep-clients

Never after the real work has started: issued documents must be kept by law.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.invoicing.trial_data import clear_trial_data, count_trial_data


class Command(BaseCommand):
    help = "Delete the trial reservations, guests, invoices and clients before the real work starts."

    def add_arguments(self, parser):
        parser.add_argument("--database", help="The name of the database, to confirm. It cannot be undone.")
        parser.add_argument("--keep-clients", action="store_true")

    def handle(self, *args, database, keep_clients, **options):
        name = str(connection.settings_dict["NAME"])
        if database is not None and database != name:
            raise CommandError(f"This is the database {name}, not {database}. Nothing was deleted.")
        clear = clear_trial_data if database else count_trial_data
        for what, count in clear(keep_clients=keep_clients).items():
            self.stdout.write(f"{count:>8}  {what}")
        if database:
            self.stdout.write(
                self.style.SUCCESS("Deleted. The invoice books start from their first numbers.")
            )
        else:
            self.stdout.write(f"Nothing was deleted. Make a backup, then run with --database {name}")
