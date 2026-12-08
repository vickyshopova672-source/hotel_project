"""Issue a one-time superadmin recovery code from the server.

    python manage.py issue_recovery_code [--minutes 30]

Then open the recovery page of the application and enter the code and a new
password. Without server access a DBA can do the same with docs/recovery/*.sql.
"""

from django.core.management.base import BaseCommand

from apps.accounts import services


class Command(BaseCommand):
    help = "Print a one-time code for resetting the superadmin password."

    def add_arguments(self, parser):
        parser.add_argument("--minutes", type=int, default=30)

    def handle(self, *args, minutes, **options):
        code = services.issue_recovery_code(minutes)
        self.stdout.write(f"Recovery code (single use, valid up to {minutes} min): {code}")
