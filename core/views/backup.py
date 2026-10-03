from django.contrib.auth.decorators import login_required
from django.http import HttpResponse

from core.services.backups import backup_filename, sqlite_snapshot


@login_required
def download_backup(request):
    response = HttpResponse(sqlite_snapshot(), content_type="application/vnd.sqlite3")
    response["Content-Disposition"] = f'attachment; filename="{backup_filename()}"'
    return response
