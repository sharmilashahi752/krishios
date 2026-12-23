"""Start a throw-away copy of the demo farm for the Playwright screen tests.

Run by frontend/playwright.config.ts with SQLITE_PATH pointing at a test
database, so the real backend/db.sqlite3 is never touched. Gemini is switched
off (Copilot answers in offline mode) so the tests do not depend on quota."""
import os
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connections


class Command(BaseCommand):
    help = "Rebuild the screen-test database from seed_demo and run the server."

    def add_arguments(self, parser):
        parser.add_argument("--port", default="8000")

    def handle(self, *args, port, **opts):
        db = Path(settings.DATABASES["default"]["NAME"])
        if not os.environ.get("SQLITE_PATH") or db.resolve() == (settings.BASE_DIR / "db.sqlite3").resolve():
            raise CommandError("Set SQLITE_PATH to a test database; this command deletes it.")
        connections.close_all()  # Django opens the file during its start-up checks
        if db.exists():
            db.unlink()
        # Test photos must not land among the real uploads.
        settings.MEDIA_ROOT = db.with_suffix(".media")
        shutil.rmtree(settings.MEDIA_ROOT, ignore_errors=True)
        call_command("migrate", verbosity=0)
        call_command("seed_demo")
        call_command("runserver", f"127.0.0.1:{port}", use_reloader=False)
