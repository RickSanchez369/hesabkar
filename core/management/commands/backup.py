"""Write a consistent copy of the SQLite database to a backups folder and prune old copies.

    python manage.py backup                      # -> backups/backup-YYYYMMDD-HHMM.sqlite3
    python manage.py backup --dir /safe/place --keep 30

Schedule it with a cPanel cron job if automatic backups are wanted. The `backups/` folder is
git-ignored; never commit database copies.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.services.backups import backup_filename, sqlite_snapshot


class Command(BaseCommand):
    help = "Create a consistent SQLite backup and keep only the newest N copies."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dir",
            default=str(Path(settings.BASE_DIR) / "backups"),
            help="Destination folder (default: <project>/backups)",
        )
        parser.add_argument(
            "--keep", type=int, default=14, help="How many copies to keep (default 14)"
        )

    def handle(self, *args, **options):
        if options["keep"] < 1:
            raise CommandError("--keep must be at least 1")
        folder = Path(options["dir"])
        folder.mkdir(parents=True, exist_ok=True)

        target = folder / backup_filename()
        target.write_bytes(sqlite_snapshot())
        self.stdout.write(self.style.SUCCESS(f"Backup written: {target}"))

        copies = sorted(folder.glob("backup-*.sqlite3"), key=lambda p: p.name, reverse=True)
        for old in copies[options["keep"] :]:
            old.unlink()
            self.stdout.write(f"Removed old backup: {old.name}")
