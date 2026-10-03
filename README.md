# hesabkar (hesab-kargah.ir)

Persian (RTL) bookkeeping web app for a stone/jewelry workshop: customers, invoices, receipts,
inventory, expenses, financial reports (with Word export). Django + SQLite, deployed on cPanel (Passenger).

## Quick start (Windows)

```powershell
py -3.13 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env          # then set SECRET_KEY (any throwaway value locally) and DEBUG=True
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py seed_demo      # fake data, refuses to touch a DB with real customers
.venv\Scripts\python manage.py runserver
```

Demo login: `demo` / the password printed at the top of `core/management/commands/seed_demo.py`
(local use only). Never copy the production `db.sqlite3` into this folder.

## Everyday commands

| What | Command |
|---|---|
| Lint + format check + tests + security scan | `powershell -File scripts\check.ps1` |
| Tests only | `.venv\Scripts\python -m pytest` |
| Tests with coverage | `.venv\Scripts\python -m pytest --cov` |
| Format | `.venv\Scripts\ruff format .` |
| Database backup (consistent copy, prunes old ones) | `python manage.py backup --keep 14` |

## Layout

```
workshop/            project package (settings, urls, wsgi). Name is fixed by the live server.
core/
  models.py          the 8 models and the rules that belong to a single row
  signals.py         keeps Customer totals and Stone stock consistent (DB-side, atomic)
  forms.py           one form per POST action: Persian digits, Jalali dates, validation messages
  utils.py           digit/money/date parsing and rounding (single place)
  services/          business operations: invoices, payments, reports, exports (docx), backups
  views/             thin request handlers, one module per area
  templatetags/      small display filters
  management/commands/  backup, seed_demo
  tests/             pytest suite (see docs/ARCHITECTURE.md)
templates/ static/   UI: "Quiet Ledger" design (RTL, Vazirmatn, Jalali dates), HTMX + Alpine, no CDN
docs/                ARCHITECTURE.md, DECISIONS.md, DESIGN.md, DEPLOY.md
design/              design brief, review rubric, winning prototype (reference only, not deployed)
```

## Rules

- Never commit secrets, `.env`, `db.sqlite3`, logs or backups.
- Do not touch production data or the server from this repo; deployment is manual (docs/DEPLOY.md).
- Do not rename `workshop`, `core`, models or tables: the live database and the manual upload process depend on them.
