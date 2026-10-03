# Design brief: hesabkar UI redesign

## Product
Persian (RTL) bookkeeping app for a stone/jewelry workshop (hesab-kargah.ir). 1-5 trusted staff
(owner + helpers), used on desktop at the desk and on phones in the workshop. Everyone can do
everything. Today the UI is stock Bootstrap with emoji icons: it must become something a senior
product designer would admire: calm authority, craft, precision, a distinct identity.

Daily tasks (in order of frequency): enter an invoice (customer, design, stone, qty x price - discount,
paid now, cash/check), register a customer payment (settles oldest invoices first), look up a customer's
debt, record stone purchase/consumption, record an expense, run the monthly financial report and
print/export it to Word.

## Hard constraints
- Language Persian, `dir="rtl"`, `lang="fa"`. Currency Toman. Dates are Jalali (e.g. ۱۴۰۴/۰۷/۱۱).
- Numerals: display Persian digits (۱۲۳٬۴۵۰). Inputs must accept both Persian and Latin digits.
- Font: Vazirmatn (variable, self-hosted). In a prototype at `design/prototypes/<slug>/*.html` use exactly:
  `@font-face{font-family:"Vazirmatn";src:url("../../../static/vendor/fonts/Vazirmatn-Variable.woff2") format("woff2");font-weight:100 900;font-display:swap}`
- NO CDN, NO external requests, NO external images/fonts/icons. Icons = your own inline SVG (simple strokes, one consistent set).
- JS allowed: vanilla JS, or Alpine.js from `../../../static/vendor/alpine/alpine.min.js` (HTMX is at
  `../../../static/vendor/htmx/htmx.min.js` but prototypes do not need it). Nothing else.
- Latin runs (INV12, phone numbers, USD amounts) must stay LTR inside RTL text: use `<bdi>` or `dir="ltr"` spans
  and `unicode-bidi: isolate`. Never push direction hacks onto the user.
- Weight budget: CSS <= 45 KB and JS <= 15 KB per direction (unminified is fine). No build step.
- Light AND dark theme (prefers-color-scheme + a visible toggle that persists in localStorage with try/catch).
- WCAG AA contrast for text and UI boundaries, visible focus rings, >= 44px touch targets on mobile, honour
  `prefers-reduced-motion`.
- Responsive: designed at 390px, 768px and 1440px. No horizontal page scroll. Wide tables must degrade
  to cards/stacked rows on phones, never to a squeezed unreadable table.

## Screens to build (each direction)
Create `design/prototypes/<slug>/` containing:
1. `index.html`    Dashboard (home)
2. `invoices.html` Invoice list + filter/search + "new invoice" flow (drawer/sheet/modal: your call)
3. `login.html`    Login
4. `tokens.css`    ALL design tokens as CSS custom properties (see naming below)
5. `app.css`       components + layout (imports nothing; `tokens.css` is linked separately)
6. `app.js`        theme toggle, drawer, customer combobox (type-ahead over the sample customers),
                   live invoice total (qty x unit price - discount, remaining = total - paid, Persian digits output),
                   mobile nav. Keep it small and readable.
7. `NOTES.md`      <= 200 words: concept, palette (hex), type scale, what makes it distinctive, honest weaknesses.
8. `shots/`        PNG screenshots you took yourself (see "Verify visually"): dashboard, invoices (+ open drawer),
                   login at 1440 and 390 widths, light and dark (>= 6 images).

Dashboard must contain real information design, not decoration: greeting + date, KPI strip (this month's
sales, expenses, cash received, outstanding debt), a sales-vs-expense chart drawn with inline SVG (last 6
Jalali months), "needs attention" list (checks due within 10 days, low stone stock), recent invoices, quick
actions (new invoice, register payment, new expense, stone movement). Include nav for ALL areas of the app:
Dashboard, Invoices, Customers, Inventory, Expenses, Financial report, User stats, Logout (+ backup download
as a low-key utility). Show an active state. Include one empty state and one error/validation example somewhere.

Invoice flow fields (names are the backend contract; keep them as `name=` attributes): `date`, `issuer`,
`customer` (or `new_customer_name`, `new_customer_phone`, `new_customer_address`), `design`, `stone`,
`design_price_per_piece`, `quantity`, `discount`, `amount_paid`, `payment_type` (cash|check),
`check_due_date` (only when check), `note`. Money inputs show thousands separators while typing.

## Token naming (so the winner ports to Django templates without rework)
`--color-bg --color-surface --color-surface-2 --color-border --color-text --color-text-muted --color-primary
--color-primary-contrast --color-accent --color-success --color-warning --color-danger --color-info`
`--radius-sm/md/lg --space-1..8 --shadow-1/2/3 --font-sans --text-xs..3xl --leading-* --ease --dur-1/2`
Dark theme overrides the same names under `[data-theme="dark"]` and `@media (prefers-color-scheme: dark)`
(guard: `:root:not([data-theme="light"])`).

## Shared sample data (use these so directions are comparable; invent extra rows consistently)
- Shop: «کارگاه سنگ‌بری آریا»; user: «سینا» (owner). Today: ۱۴۰۴/۰۷/۱۱.
- Month KPIs (Mehr 1404): sales ۴۸٬۵۲۰٬۰۰۰ تومان; expenses ۶٬۳۱۰٬۰۰۰; cash received ۳۲٬۴۰۰٬۰۰۰; outstanding debt ۱۶٬۱۲۰٬۰۰۰
  (previous month: ۴۱٬۲۰۰٬۰۰۰ / ۵٬۸۰۰٬۰۰۰ / ۳۰٬۱۰۰٬۰۰۰ / ۱۴٬۹۰۰٬۰۰۰).
- Sales by month (million Toman), last 6 months: ۳۱, ۳۸, ۲۹, ۴۴, ۴۱, ۴۸; expenses: ۵, ۶, ۷, ۵, ۶, ۶.
- Customers: رضا احمدی, مریم کاظمی, علی‌اکبر صادقی, فاطمه نوری, حسین جعفری, زهرا موسوی, محمد رضایی, سمیرا حیدری.
- Designs: گل‌دار کلاسیک, هندسی مدرن, ترنج, اسلیمی. Stones: سنگ سفید (موجودی ۲۲٫۵ کارتن), سنگ مشکی (۳٫۰ - low), سنگ سبز (۱۱), سنگ طوسی (۱٫۵ - low).
- Invoices (number, date, customer, design, qty, total, paid, remaining, type):
  INV48 ۱۴۰۴/۰۷/۱۰ رضا احمدی هندسی مدرن ۴ ۷٬۲۰۰٬۰۰۰ ۷٬۲۰۰٬۰۰۰ ۰ نقدی;
  INV47 ۱۴۰۴/۰۷/۰۹ مریم کاظمی ترنج ۲٫۵ ۵٬۱۰۰٬۰۰۰ ۲٬۰۰۰٬۰۰۰ ۳٬۱۰۰٬۰۰۰ چک (سررسید ۱۴۰۴/۰۸/۱۵);
  INV46 ۱۴۰۴/۰۷/۰۶ علی‌اکبر صادقی گل‌دار کلاسیک ۶ ۹٬۶۰۰٬۰۰۰ ۴٬۸۰۰٬۰۰۰ ۴٬۸۰۰٬۰۰۰ نقدی;
  INV45 ۱۴۰۴/۰۷/۰۴ فاطمه نوری اسلیمی ۳ ۴٬۲۰۰٬۰۰۰ ۴٬۲۰۰٬۰۰۰ ۰ نقدی;
  INV44 ۱۴۰۴/۰۷/۰۲ حسین جعفری هندسی مدرن ۵ ۹٬۰۰۰٬۰۰۰ ۰ ۹٬۰۰۰٬۰۰۰ چک (سررسید ۱۴۰۴/۰۷/۲۰);
  INV43 ۱۴۰۴/۰۶/۲۹ زهرا موسوی ترنج ۲ ۳٬۴۰۰٬۰۰۰ ۳٬۴۰۰٬۰۰۰ ۰ نقدی; ... (at least 12 rows for the list page).
- Checks due: حسین جعفری ۹٬۰۰۰٬۰۰۰ تا ۱۴۰۴/۰۷/۲۰ (۹ روز دیگر); مریم کاظمی ۳٬۱۰۰٬۰۰۰ تا ۱۴۰۴/۰۸/۱۵.

## Verify visually (mandatory, iterate at least twice)
Headless Edge works in this environment. Example (PowerShell):
`& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new --disable-gpu --hide-scrollbars --window-size=1440,1000 --screenshot=C:\dev\hesabkar\design\prototypes\<slug>\shots\dash-1440.png "file:///C:/dev/hesabkar/design/prototypes/<slug>/index.html"`
Use `--window-size=390,844` for phone. For dark mode or an open drawer, add a URL hash/query that your
app.js honours (e.g. `index.html#dark`, `invoices.html#new`) so screenshots are reproducible.
Open the PNGs with the Read tool and critique yourself brutally: alignment, spacing rhythm, hierarchy, Persian
text shaping, digit/Latin direction, overflow, contrast. Fix and re-shoot. Do not hand in unseen work.
You have no access to the shared Browser pane; use only headless Edge.

## Quality bar
A designer who opens it should be impressed within 5 seconds and find no sloppy detail after 5 minutes.
Restraint over decoration; one strong idea executed everywhere; consistent spacing scale; real
typographic hierarchy; tabular numerals for money; tasteful motion (<= 200ms, ease-out); no emoji; no stock
look; no purple-gradient cliches unless your direction truly earns it. Be honest in NOTES.md about weaknesses.

## Working style (important: a previous run stalled)
Write each file in its own moderately sized Write call (split app.css into 2-3 chunks by appending with
separate calls or several files imported via <link>). Never emit one huge file in a single step. Take a
screenshot right after the first page renders, then iterate. Keep reasoning short; spend effort on the
files and on looking at screenshots. Mobile (390px) is first-class in every direction.

## Boundaries
Write ONLY inside `design/prototypes/<slug>/` (your slug). Do not edit any other file in the repo, do not run
git, do not install anything, do not use the network.
