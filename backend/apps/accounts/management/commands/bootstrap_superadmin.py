"""Create the single superadmin of a new installation.

Interactive (asks for the password twice):
    python manage.py bootstrap_superadmin --email boss@example.com --first-name Ivan --last-name Petrov

Non-interactive, e.g. first start of a container (the password must be changed at first login):
    DJANGO_SUPERADMIN_PASSWORD=... python manage.py bootstrap_superadmin --email ... --no-input
"""

import getpass
import os

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts import services
from apps.accounts.models import User
from apps.core.exceptions import DomainError

PASSWORD_ENV = "DJANGO_SUPERADMIN_PASSWORD"


class Command(BaseCommand):
    help = "Create the superadmin (only once per installation)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--first-name", required=True)
        parser.add_argument("--last-name", required=True)
        parser.add_argument(
            "--no-input",
            action="store_true",
            help=f"Read the password from ${PASSWORD_ENV} and require a change at first login.",
        )
        parser.add_argument(
            "--if-missing",
            action="store_true",
            help="Do nothing (and succeed) when a superadmin already exists. For container start-up.",
        )

    def handle(self, *args, email, first_name, last_name, no_input, if_missing, **options):
        if if_missing and User.all_objects.filter(superadmin_flag=True).exists():
            self.stdout.write("Superadmin already exists; nothing to do.")
            return
        if no_input:
            password = os.environ.get(PASSWORD_ENV, "")
            if not password:
                raise CommandError(f"Set {PASSWORD_ENV} when using --no-input.")
        else:
            password = getpass.getpass("Password: ")
            if password != getpass.getpass("Password (again): "):
                raise CommandError("Passwords do not match.")

        try:
            user = services.create_superadmin(
                email=email,
                first_name=first_name,
                last_name=last_name,
                password=password,
                must_change_password=no_input,
            )
        except ValidationError as exc:
            raise CommandError("Password rejected: " + " ".join(exc.messages)) from exc
        except DomainError as exc:
            raise CommandError(exc.message) from exc

        self.stdout.write(self.style.SUCCESS(f"Superadmin {user.email} created."))
