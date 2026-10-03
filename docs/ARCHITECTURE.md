# Architecture

## Request flow

```
URL (core/urls.py) -> view (core/views/*) -> form (core/forms.py)      validates + normalises input
                                         -> service (core/services/*)  business rules, atomic
                                         -> model (+ signals)          persistence, derived caches
                                         -> template (templates/*)     RTL UI
```

* **Forms** turn Persian digits/separators and Jalali dates into clean Python values and produce
  Persian error messages. No view reads `request.POST` values for business logic directly.
* **Services** hold every rule that spans rows (`create_invoice`, `update_invoice`,
  `receive_customer_payment`, `build_report`, ...). Each write path is wrapped in
  `transaction.atomic`: either everything is saved or nothing.
* **Models** keep rules about a single row (`Invoice.save` derives `remaining_debt`,
  `Expense.save` rejects non-positive amounts, `Design` cannot be renamed once used).
* **Signals** keep derived columns consistent regardless of the entry point:
  customer totals follow invoices; stone stock follows inventory transactions (DB-side `F()` updates).
  All handlers ignore `raw=True` (fixture loads).

## Data model (unchanged tables)

Customer 1—* Invoice (design, stone, issuer) 1—* CustomerPayment (receipts journal, `received_by`)
Stone 1—* InventoryTransaction (buy / consume) · Expense · FinancialReport (history of generated reports)

Dates are `jDateField` (stored Gregorian, used as Jalali in Python). Filtering uses Gregorian bounds.

## Reports

`core/services/reports.py` is the only place that computes sales, expenses, stone cost, debt and
"received by user". The financial page, the `.docx` export and the user statistics page call it.

## Tests

`pytest` (settings: `workshop/test_settings.py`). Layers:

| File | Covers |
|---|---|
| `test_utils.py` | digit/money/date parsing (+ property tests) |
| `test_auth_and_access.py` | login/logout, redirects, open-redirect, anonymous access to every URL |
| `test_customers.py`, `test_invoices.py`, `test_inventory.py`, `test_expenses.py` | every POST action and listing: valid, invalid, Persian digits, atomicity, query counts |
| `test_financial.py` | report math, PRG, `.docx` export, user statistics |
| `test_models_and_migrations.py` | model rules, protection, admin smoke, migration drift + data migration |
| `test_security_and_settings.py` | CSRF, settings fail-fast, HTTPS flags, backup download |
| `test_filters_and_commands.py` | template filters, login throttle, backup/seed commands |

Run all checks: `powershell -File scripts\check.ps1`. The suite also passes on Django 4.2.
