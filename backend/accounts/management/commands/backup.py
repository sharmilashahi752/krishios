from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts import backup


class Command(BaseCommand):
    help = "Save the database and the uploaded files in one checked ZIP."

    def add_arguments(self, parser):
        parser.add_argument("--to", default=str(settings.BACKUP_DIR), help="folder for the backups")
        parser.add_argument("--keep", type=int, default=14, help="how many backups to keep (0 = all)")

    def handle(self, *args, to, keep, **opts):
        if keep < 0:
            raise CommandError("--keep cannot be negative.")
        try:
            path, files, removed = backup.create(Path(to), keep)
        except (backup.BackupError, OSError) as e:
            raise CommandError(f"No backup was made. {e}") from None
        self.stdout.write(f"{path} ({path.stat().st_size / 1e6:.1f} MB, {files} uploaded files); removed {removed} old")
