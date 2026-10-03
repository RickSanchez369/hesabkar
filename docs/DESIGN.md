# UI design (how the redesign was decided)

Six independent directions were prototyped (lapis-gold, quiet-ledger, turquoise-tile, obsidian-dark,
data-forward, bazaar-terracotta; brief in `design/BRIEF.md`), then reviewed by four reviewers with
separate lenses (typography/accessibility, hierarchy and distinctiveness, mobile and implementability,
invoice-entry ergonomics; rubric in `design/REVIEW_RUBRIC.md`).

**Winner: "Quiet Ledger"**: paper and ink, hairline rules, one vermilion accent used only for what
needs attention (debt, due checks, errors). It scored best on typography/RTL craft and distinctiveness.
Borrowed from the others:

| From | Idea |
|---|---|
| lapis-gold | mobile bottom bar with a raised "new invoice" button; weight-contrast greeting |
| bazaar-terracotta | combobox that highlights the first match (type + Enter), focus trap and focus return in the drawer |
| data-forward | filter-aware summary strip (count / total / remaining), customer debt shown inside the combobox, error-count banner |
| turquoise-tile | status vocabulary: counts on filter chips, overdue-check state, due date under the badge |

Fixes applied from the reviews: focus ring has its own blue (not the accent/error colour), body text
16px, light weight only on display sizes (>= 28px), zero amounts shown as a muted dash (the Persian zero
is a dot), long names are clipped with an ellipsis, "save and next" in the invoice drawer, overpayment
and over-discount are blocked in the form (and by the server), names/numbers are `<bdi>`-isolated.

## Implementation

* Tokens `static/css/tokens.css` (light/dark, `data-theme` + `prefers-color-scheme`), components
  `static/css/app.css`, behaviour `static/js/app.js`. Self-hosted font/htmx/Alpine in `static/vendor/`.
* Invoice drawer: HTMX loads `invoices/new/` or `invoices/<id>/edit/` (a form partial), submits with
  `hx-post`; on success the server answers `204 + HX-Redirect` (full reload shows the flash message),
  on errors `422` with the form re-rendered (typed values preserved). Alpine components: `invoiceForm`
  (live totals), `customerCombo` (type-ahead on `/ajax/customers/`, shows debt).
* The invoice list filters via HTMX (`#invoice-results` partial). Other forms (customers, payments,
  inventory, expenses) are static `<template>` drawers cloned by `openFormTemplate` in `app.js`.
* Dashboard numbers come from `core/services/dashboard.py`; the chart geometry is computed in Python
  (`chart_geometry`) and rendered as inline SVG, so there is no chart library.
* The prototype that won is kept in `design/prototypes/quiet-ledger/` for reference only (not deployed).

## Known gaps

* No Jalali date-picker widget (dates are typed; both digit systems and `/` or `-` are accepted).
* Persian zero renders as a dot by design of the digit set; large totals use weight 600-700 to stay legible.
* Nothing was tested in Safari/old Android WebViews; verified in Chromium (light, dark, 390px and 1440px).
