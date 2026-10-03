# Decisions (why the code looks the way it does)

| # | Decision | Why |
|---|---|---|
| 1 | Keep project package `workshop`, app `core`, all models/tables | The live SQLite DB, `django_migrations` rows, `passenger_wsgi.py` and manual FTP upload all depend on these names. A rename buys nothing and risks production data. |
| 2 | Split `views.py` into `core/views/*` (thin) + `core/services/*` (rules) + `core/forms.py` (input) | The 883-line view mixed parsing, rules, queries and rendering; none of it was testable. URL names and template contexts are unchanged. |
| 3 | `Invoice.amount_paid` is the source of truth for debt; `CustomerPayment` is the receipts journal | Matches how the live data was written. Every payment that reduces a debt now also writes a receipt row linked to that invoice, so reports can trace each Toman. |
| 4 | One definition of "received by user": SUM of `CustomerPayment.amount` where `received_by = user` in the period | Financial page, Word export and user statistics used three different definitions and showed different numbers. |
| 5 | Money stays whole-Toman `Integer`; amounts are rounded half-up in one helper (`utils.to_toman`) | Toman has no sub-unit. The old code silently truncated `int * Decimal` into integer columns. |
| 6 | `Customer.total_debt/total_paid` and `Stone.stock_box` are caches kept by signals using DB-side aggregates/`F()` | Columns exist in the live DB (no destructive migration); signals guarantee consistency from views, admin and shell; both are read-only in the admin. |
| 7 | Foreign keys from invoices to customer/design/stone (and payments to customer) are `PROTECT` | Deleting a stone or customer used to cascade-delete invoices and payments. |
| 8 | Business errors are messages, not 500s: forms validate, services raise `BusinessRuleError`, views flash them | Any bad input used to crash the request. |
| 9 | Invoice numbers: `INV<max numeric suffix + 1>`, retried on a unique-constraint collision | The old "last row + 1" produced `INV2` first, broke on a non-INV last number and raced. |
| 10 | Financial report: POST → save → redirect to `?report=<id>` (PRG); export takes the same id | A page refresh used to create a duplicate report; export used to print the latest report of *anyone*. The page and the export both recompute from the saved period/rate, so they always agree. |
| 11 | `download_backup` stays open to every logged-in user | Product decision: few users, all trusted with everything. Accepted risk: the DB file contains password hashes and sessions. The download now uses `serialize()` for a consistent copy. |
| 12 | `SECRET_KEY` is mandatory when `DEBUG` is off; `HTTPS=True` switches on secure cookies/HSTS | Removes the public fallback key. HTTPS flags are opt-in so a plain-HTTP host cannot lock itself out. |
| 13 | Django range 4.2–5.2 supported and tested in both | Server version unknown; 4.2 LTS is out of support, 5.2 LTS is the target. |
| 14 | Login throttling: 5 failures per (IP, username) per 15 min, cache-based | Cheap protection against password guessing. Per-process cache on shared hosting is a soft limit. |
| 15 | Frontend: Django templates + HTMX + Alpine.js, everything self-hosted, no build step; design "Quiet Ledger" chosen from 6 prototypes after 4 independent reviews (docs/DESIGN.md) | cPanel manual upload and no Node on the server; no external CDNs (unreliable from Iran). |
| 16 | Invoice entry is a drawer loaded by HTMX; validation errors come back as `422` + the re-rendered form | Keeps typed values, no 20 hidden modals per page, works without custom JS routing. |
| 17 | No Jalali date-picker widget; dates are typed and parsed tolerantly | The old picker needed jQuery and was the heaviest dependency; typing is faster for daily entry. A lightweight picker can be added later. |

## Known limitations (deliberate, documented)

- Editing an invoice's `amount_paid` does not rewrite the receipts journal (a receipt row exists
  only for payments made at creation or via "register payment").
- Stock may go negative if more is consumed than bought (workshops record purchases late).
- Stone cost in reports uses the stone's *current* USD price, not the price at consumption time.
- Invoices have a single design and stone (no line items).
