# hesabkar (hesab-kargah.ir)
Persian (RTL) bookkeeping web app for a stone/jewelry workshop: customers, invoices, receipts, inventory, expenses, financial report. Live on cPanel (Passenger). `main` = what was live (2026-10-02 cPanel backup); the `refactor/v2` branch holds the restructuring described in `docs/`.

## Stack
- Django, supported range 4.2 LTS - 5.2 LTS (both tested; real server version still unconfirmed), Python 3.11+ (server 3.11, local 3.13)
- DB: SQLite (`db.sqlite3`, NOT in repo).
- Apps: `workshop/` (settings, urls, wsgi; name fixed by the live server) and `core/` (everything else). Layers: `views/` (thin) -> `forms.py` (input) -> `services/` (rules, atomic) -> `models.py` + `signals.py`. Reports are computed only in `services/reports.py`. See `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`.
- UI: Django templates, RTL, Vazirmatn, Jalali dates (django-jalali, jdatetime), docx export (python-docx). "Quiet Ledger" design (`static/css`, `static/js/app.js`), HTMX + Alpine.js self-hosted under `static/vendor/` (no CDN, no build step). See `docs/DESIGN.md`.
- Config via `.env` (python-dotenv): SECRET_KEY (required unless DEBUG), DEBUG, ALLOWED_HOSTS, HTTPS, EMAIL_*. `.env` is not in the repo; see `.env.example`.

## Run locally
- `py -3.13 -m venv .venv` then `.venv\Scripts\pip install -r requirements-dev.txt`
- set a throwaway `SECRET_KEY` (env var or local `.env`), `.venv\Scripts\python manage.py migrate`, `seed_demo` (fake data), `runserver`
- Everything: `powershell -File scripts\check.ps1` (ruff, format, django check, migrations, pytest+coverage, bandit)
- Local DB must be empty/fake. Never copy production `db.sqlite3` into this folder.

## Deploy (cPanel, manual) - see `docs/DEPLOY.md`
- Claude cannot reach the server. List changed files with `git diff --name-only <last-deployed-commit>..HEAD`; upload via File Manager/FTP into `public_html/myapp/`, back up the originals first. Also delete `core/views.py` and `core/tests.py` on the server (replaced by packages).
- `.env` on the server MUST have `SECRET_KEY` (app refuses to start without it). Set `HTTPS=True` only if the site is served over HTTPS.
- Model/migration changes need `migrate` on the server against the live SQLite: back up `db.sqlite3` first. Static changes need `collectstatic`. Restart Passenger via `tmp/restart.txt`.

## Rules
- Never commit secrets, `.env`, `db.sqlite3`, logs, backups. Never put DB passwords in settings.py.
- Do not touch production data or the server; edits are local only.
- Do not rename `workshop`, `core`, models, tables or URL names.
- Product decision: all logged-in users may do everything (incl. backup download). Do not add role restrictions unless asked.
- UI is Persian/RTL: keep templates RTL, use Vazirmatn, Jalali dates, Persian digits for display, accept both digit systems on input.
- Commit/push only when asked.

## Known limitations
See the end of `docs/DECISIONS.md` (receipts journal not rewritten on invoice edit; stock may go negative; stone cost uses current USD price).
