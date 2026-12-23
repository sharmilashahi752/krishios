from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts import backup


class Command(BaseCommand):
    help = "Bring the database and uploads back from a backup. Everything recorded since then is replaced."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--yes", action="store_true", help="do it; without this the backup is only checked")

    def handle(self, *args, file, yes, **opts):
        try:
            names = backup.check(file)
            if not yes:
                self.stdout.write(f"The backup is complete ({len(names) - 1} uploaded files). Stop KrishiOS, then run this again "
                                  "with --yes to replace the current data.")
                return
            before, *_ = backup.create(Path(settings.BACKUP_DIR), keep=0)  # the way back
            files = backup.restore(file)
        except (backup.BackupError, OSError) as e:
            raise CommandError(str(e)) from None
        self.stdout.write(f"Restored the database and {files} uploaded files. The data from before is in {before}")
