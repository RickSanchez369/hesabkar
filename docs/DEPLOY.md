# Deployment (cPanel / Passenger, manual)

Claude and this repo cannot reach the server. Deployment is: back up, upload changed files,
migrate, collectstatic, restart. Do the steps in order.

## 0. Pre-flight (once, on the server)

1. **`.env` must contain `SECRET_KEY`.** Since the refactor the app refuses to start without it
   (the old insecure fallback key is gone). Check in cPanel File Manager: `public_html/myapp/.env`.
2. Decide `HTTPS`: set `HTTPS=True` in `.env` only if the site is served over HTTPS. It turns on
   secure cookies, SSL redirect and HSTS (30 days). With plain HTTP leave it `False`, otherwise login breaks.
3. Record the real versions (cPanel terminal, inside the app's virtualenv):
   `python -c "import django, sqlite3, sys; print(sys.version); print(django.get_version(), sqlite3.sqlite_version)"`
   - Python must be **3.11 or newer** (the backup download uses `sqlite3.Connection.serialize`).
   - Django 4.2 and 5.2 are both supported and tested; this release does not require an upgrade.
4. Packages needed in the server virtualenv: Django, django-jalali, jdatetime, persiantools,
   python-docx, python-dotenv (`dotenv` imports come from python-dotenv; it is probably already there).

## 1. Back up (always)

- Download/copy `db.sqlite3` and keep it somewhere safe.
- Copy the current `core/`, `workshop/`, `templates/`, `static/` folders (or zip them).

## 2. Upload

List the changed files: `git diff --name-only <last-deployed-commit>..HEAD`
(a deleted file appears with `git diff --name-status`; delete those on the server too).

**Delete on the server** (they were replaced by packages; leaving them causes confusion):
- `core/views.py` (replaced by the `core/views/` folder)
- `core/tests.py` (replaced by `core/tests/`)
- stale `core/__pycache__/*.pyc` files for those modules

Upload the rest into `public_html/myapp/` keeping folder structure. Do not upload `.venv*`,
`db.sqlite3`, `.env`, `staticfiles/`, `design/`, `core/tests/`, `.pytest_cache`, `.ruff_cache`, `.hypothesis`.
The UI redesign adds/changes everything under `static/` and `templates/`: upload both folders completely
(the old Bootstrap/jQuery/Select2 files in `static/css` and `static/js` were removed; delete them on the
server too, then run `collectstatic`).

## 3. Migrate (state-changing!)

With the database backed up: `python manage.py migrate`

- `0003` changes delete rules (PROTECT; Django-level only, no table change) and adds 4 indexes. No data is modified.
- `0004` recomputes `Customer.total_debt/total_paid` from invoices (cache columns only).

## 4. Static files and restart

- `python manage.py collectstatic --noinput` is REQUIRED for this release (new CSS/JS, self-hosted font,
  htmx, Alpine). Apache must serve `/static/` from `staticfiles/` as before. After a CSS/JS change users may
  need a hard refresh (Ctrl+F5) once.
- Restart Passenger: touch/replace `tmp/restart.txt`.

## 5. Smoke test (2 minutes)

Log in; open Customers, Invoices, Inventory, Expenses, Financial; create and delete nothing real:
open a customer's payment dialog and cancel; run a Financial report for a past month and open
the Word export. Watch `stderr.log` for tracebacks.

## Rollback

Restore the backed-up folders and `db.sqlite3`, restart Passenger. (If you only roll back the
code, leave the migrations applied: the new indexes are harmless to the old code and `0004` only
rewrote cache columns.)

## Optional: scheduled backups

cPanel cron (daily): `cd ~/public_html/myapp && ~/virtualenv/.../bin/python manage.py backup --keep 14`.
Backups land in `backups/` (git-ignored). Copy them off the server regularly.
