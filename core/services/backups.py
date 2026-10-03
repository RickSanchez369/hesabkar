from django.db import connection
from django.utils import timezone


def sqlite_snapshot():
    """Consistent byte image of the live SQLite database (safe while requests are writing)."""
    connection.ensure_connection()
    return connection.connection.serialize()


def backup_filename(now=None):
    now = timezone.localtime(now or timezone.now())
    return f"backup-{now:%Y%m%d-%H%M}.sqlite3"
