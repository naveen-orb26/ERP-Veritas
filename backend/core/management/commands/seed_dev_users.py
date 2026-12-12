"""
Create one local test user per role for development and manual testing.

    python manage.py seed_dev_users

Passwords are generated once and written to backend/dev_test_users.local.json
(git-ignored). Re-running keeps existing users and their recorded passwords.
Refuses to run when DEBUG is off.
"""

import json
import secrets
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from users.models import User

CREDENTIALS_FILE = Path(settings.BASE_DIR) / "dev_test_users.local.json"
DOMAIN = "veritas.test"


class Command(BaseCommand):
    help = "Create local test users (one per role); credentials go to dev_test_users.local.json"

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_dev_users only runs with DEBUG=True.")

        stored = {}
        if CREDENTIALS_FILE.exists():
            stored = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))

        for role, _label in User.ROLE_CHOICES:
            email = f"{role}@{DOMAIN}"
            password = stored.get(email) or secrets.token_urlsafe(12)
            user, created = User.objects.get_or_create(
                email=email,
                defaults={"role": role, "is_active": True},
            )
            if created or email not in stored:
                user.role = role
                user.set_password(password)
                user.save()
            stored[email] = password
            self.stdout.write(f"{'created' if created else 'exists '} {email} ({role})")

        CREDENTIALS_FILE.write_text(json.dumps(stored, indent=2), encoding="utf-8")
        self.stdout.write(f"Credentials recorded in {CREDENTIALS_FILE.name} (git-ignored).")
