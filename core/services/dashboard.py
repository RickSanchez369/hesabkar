"""Numbers for the home dashboard. Pure read-side logic; every figure is derived from the
same tables the reports use (sales = invoice totals, received = receipts journal)."""

from decimal import Decimal

import jdatetime
from django.db.models import Sum
from django.db.models.functions import Coalesce

from core.models import Customer, CustomerPayment, Expense, Invoice, Stone

LOW_STOCK_THRESHOLD = Decimal("5")
CHECKS_WINDOW_DAYS = 30
MONTHS_IN_SERIES = 6


def month_bounds(year, month):
    """(first_day, last_day) of a Jalali month as jdatetime.date."""
    first = jdatetime.date(year, month, 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    last = jdatetime.date(next_year, next_month, 1) - jdatetime.timedelta(days=1)
    return first, last


def shift_month(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def _sum(queryset, field, start, end, date_field="date"):
    queryset = queryset.filter(
        **{f"{date_field}__gte": start.togregorian(), f"{date_field}__lte": end.togregorian()}
    )
    return queryset.aggregate(total=Coalesce(Sum(field), 0))["total"]


def _delta_percent(current, previous):
    """% change vs previous period; None when there is nothing to compare with."""
    if not previous:
        return None
    return round((current - previous) * 100 / previous)


def month_totals(year, month):
    start, end = month_bounds(year, month)
    return {
        "sales": _sum(Invoice.objects.all(), "total_price", start, end),
        "expenses": _sum(Expense.objects.all(), "amount", start, end),
        "received": _sum(CustomerPayment.objects.all(), "amount", start, end),
    }


def monthly_series(today, months=MONTHS_IN_SERIES):
    """Oldest -> newest list of {year, month, sales, expenses} ending with today's month."""
    series = []
    for offset in range(-(months - 1), 1):
        year, month = shift_month(today.year, today.month, offset)
        totals = month_totals(year, month)
        series.append(
            {"year": year, "month": month, "sales": totals["sales"], "expenses": totals["expenses"]}
        )
    return series


_NICE_STEPS = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000]


def _nice_step(maximum):
    for step in _NICE_STEPS:
        if maximum / step <= 5:
            return step
    return _NICE_STEPS[-1]


def _short(value):
    """12.0 -> '12', 4.5 -> '4.5'"""
    return f"{value:.1f}".rstrip("0").rstrip(".") if value % 1 else str(int(value))


def chart_geometry(series, *, width, height, bar_sales, bar_expense, top=30, bottom=34, axis=58):
    """Pure geometry for the sales-vs-expense bar chart (values in million Toman).

    Time runs right-to-left (oldest on the right) to match the RTL page; the y axis labels sit at
    the right edge. Returns plain numbers/strings so the template only has to loop.
    """
    sales = [row["sales"] / 1_000_000 for row in series]
    expenses = [row["expenses"] / 1_000_000 for row in series]
    maximum = max([*sales, *expenses, 1])
    step = _nice_step(maximum)
    top_value = step * (int(maximum // step) + (1 if maximum % step else 0))
    baseline = height - bottom
    plot_height = baseline - top
    plot_right = width - axis
    slot = plot_right / len(series)

    def y_of(value):
        return round(baseline - plot_height * value / top_value, 1)

    grid = [
        {"y": y_of(v), "ty": round(y_of(v) + 4, 1), "label": str(v)}
        for v in range(0, int(top_value) + 1, step)
    ]
    groups = []
    for index, row in enumerate(series):
        center = plot_right - slot * (index + 0.5)
        s_h = plot_height * sales[index] / top_value
        e_h = plot_height * expenses[index] / top_value
        groups.append(
            {
                "year": row["year"],
                "month": row["month"],
                "current": index == len(series) - 1,
                "center": round(center, 1),
                "sales": {
                    "x": round(center - bar_sales / 2, 1),
                    "y": round(baseline - s_h, 1),
                    "w": bar_sales,
                    "h": round(s_h, 1),
                    "label": _short(sales[index]),
                    "label_y": round(baseline - s_h - 7, 1),
                },
                "expense": {
                    "x": round(center - bar_sales / 2 - bar_expense - 2, 1),
                    "y": round(baseline - e_h, 1),
                    "w": bar_expense,
                    "h": round(e_h, 1),
                    "label": _short(expenses[index]),
                    "label_y": round(baseline - e_h - 7, 1),
                },
                "label_x": round(center - (bar_expense + 2) / 2, 1),
            }
        )
    return {
        "width": width,
        "height": height,
        "baseline": baseline,
        "plot_left": 4,
        "plot_right": round(plot_right, 1),
        "axis_x": width - 4,
        "label_y": height - 8,
        "grid": grid,
        "groups": groups,
    }


def kpis(today):
    current = month_totals(today.year, today.month)
    prev_year, prev_month = shift_month(today.year, today.month, -1)
    previous = month_totals(prev_year, prev_month)
    debt = Invoice.objects.aggregate(total=Coalesce(Sum("remaining_debt"), 0))["total"]
    open_invoices = Invoice.objects.filter(remaining_debt__gt=0).count()
    return {
        "sales": current["sales"],
        "expenses": current["expenses"],
        "received": current["received"],
        "debt": debt,
        "open_invoices": open_invoices,
        "sales_delta": _delta_percent(current["sales"], previous["sales"]),
        "expenses_delta": _delta_percent(current["expenses"], previous["expenses"]),
        "received_delta": _delta_percent(current["received"], previous["received"]),
        "previous": previous,
    }


def checks_due(today, window_days=CHECKS_WINDOW_DAYS):
    """Unpaid check invoices due within the window (overdue ones first). days_left < 0 = overdue."""
    horizon = today + jdatetime.timedelta(days=window_days)
    invoices = (
        Invoice.objects.select_related("customer")
        .filter(
            payment_type=Invoice.CHECK,
            remaining_debt__gt=0,
            check_due_date__isnull=False,
            check_due_date__lte=horizon.togregorian(),
        )
        .order_by("check_due_date", "id")
    )
    rows = []
    for invoice in invoices:
        rows.append(
            {
                "invoice": invoice,
                "customer": invoice.customer,
                "amount": invoice.remaining_debt,
                "due": invoice.check_due_date,
                "days_left": (invoice.check_due_date - today).days,
                "days_abs": abs((invoice.check_due_date - today).days),
            }
        )
    return rows


def low_stock(threshold=LOW_STOCK_THRESHOLD):
    return list(Stone.objects.filter(stock_box__lte=threshold).order_by("stock_box", "name"))


def top_debtors(limit=5):
    return list(
        Customer.objects.annotate(debt=Coalesce(Sum("invoice__remaining_debt"), 0))
        .filter(debt__gt=0)
        .order_by("-debt", "name")[:limit]
    )


def recent_invoices(limit=5):
    return list(
        Invoice.objects.select_related("customer", "design").order_by("-date", "-id")[:limit]
    )


def build_dashboard(today=None):
    today = today or jdatetime.date.today()
    series = monthly_series(today)
    checks = checks_due(today)
    stones = low_stock()
    return {
        "today": today,
        "kpis": kpis(today),
        "series": series,
        "chart_lg": chart_geometry(series, width=660, height=262, bar_sales=26, bar_expense=14),
        "chart_sm": chart_geometry(
            series, width=360, height=244, bar_sales=15, bar_expense=8, axis=40
        ),
        "month_progress": {"day": today.day, "days": month_bounds(today.year, today.month)[1].day},
        "checks_due": checks,
        "low_stock": stones,
        "attention_count": len(checks) + len(stones),
        "top_debtors": top_debtors(),
        "recent_invoices": recent_invoices(),
    }
