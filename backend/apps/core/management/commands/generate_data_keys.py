import secrets

from cryptography.fernet import Fernet
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Prints new keys for the encryption of personal data, for .env. Changes nothing."
    requires_system_checks = []

    def handle(self, *args, **options):
        self.stdout.write(f"PERSONAL_DATA_KEYS={Fernet.generate_key().decode()}")
        self.stdout.write(f"PERSONAL_DATA_INDEX_KEY={secrets.token_urlsafe(32)}")
