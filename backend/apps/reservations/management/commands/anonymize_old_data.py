"""Anonymize personal data that is older than the terms in the settings.

    python manage.py anonymize_old_data            only shows how many records it would change
    python manage.py anonymize_old_data --apply    does it; it cannot be undone

The terms are GUEST_RETENTION_YEARS and CLIENT_RETENTION_YEARS. 0 means that nothing is touched.
"""

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.dates import years_before
from apps.parties import retention as clients
from apps.reservations import retention as guests


class Command(BaseCommand):
    help = "Anonymize guests and clients after the terms in the settings."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Really do it. It cannot be undone.")

    def handle(self, *args, apply, **options):
        today = timezone.localdate()
        if years := settings.GUEST_RETENTION_YEARS:
            since = years_before(today, years)
            count = guests.anonymize_expired_guests(since) if apply else guests.expired_guests(since).count()
            self.report("Guests who left", since, count, apply)
        else:
            self.stdout.write("Guests: GUEST_RETENTION_YEARS is not set.")
        if years := settings.CLIENT_RETENTION_YEARS:
            since = years_before(today, years)
            skipped = 0
            if apply:
                count, skipped = clients.anonymize_unused_clients(since)
            else:
                count = clients.unused_clients(since).count()
            self.report("Clients last used", since, count, apply)
            if skipped:
                self.stdout.write(f"  left because of an unfinished reservation or invoice: {skipped}")
        else:
            self.stdout.write("Clients: CLIENT_RETENTION_YEARS is not set.")

    def report(self, what, since, count, apply):
        done = "anonymized" if apply else "would be anonymized (run with --apply)"
        self.stdout.write(f"{what} before {since}: {count} {done}")
