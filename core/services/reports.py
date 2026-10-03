"""Single source of truth for every report: the financial report page, its Word export and the
per-user statistics page all derive their numbers from here.

"Received by a user" means: the sum of CustomerPayment rows whose received_by is that user.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from django.contrib.auth import get_user_model

from core.models import CustomerPayment, Expense, FinancialReport, InventoryTransaction, Invoice
from core.utils import to_toman

UNKNOWN_USER = "نامشخص"


@dataclass
class ReportData:
    """Live figures for a period. Attribute names mirror FinancialReport so templates work with both."""

    start_date: object
    end_date: object
    usd_rate: Decimal
    total_pieces_sold: int = 0
    total_sales_amount: int = 0
    total_stone_cost: int = 0
    total_expenses: int = 0
    net_profit: int = 0
    total_received: int = 0
    total_unpaid: int = 0
    invoices: list = field(default_factory=list)
    expenses: list = field(default_factory=list)
    stone_consumptions: list = field(default_factory=list)
    customers_data: dict = field(default_factory=dict)
    users_data: dict = field(default_factory=dict)
    saved: FinancialReport | None = None

    @property
    def id(self):
        return self.saved.id if self.saved else None

    @property
    def created_by(self):
        return self.saved.created_by if self.saved else None

    @property
    def created_at(self):
        return self.saved.created_at if self.saved else None


def _range(start, end):
    """Gregorian bounds for DB filters (either side may be None)."""
    return (start.togregorian() if start else None, end.togregorian() if end else None)


def filter_by_dates(queryset, start, end, field_name="date"):
    g_start, g_end = _range(start, end)
    if g_start:
        queryset = queryset.filter(**{f"{field_name}__gte": g_start})
    if g_end:
        queryset = queryset.filter(**{f"{field_name}__lte": g_end})
    return queryset


def _new_user_bucket(username):
    return {
        "username": username,
        "invoice_received": 0,
        "manual_received": 0,
        "net_received": 0,
        "total_debt": 0,
        "check_count": 0,
        "checks": [],
    }


def build_report(start, end, usd_rate):
    """Compute everything for [start, end] (jdatetime dates, inclusive) at the given USD rate."""
    data = ReportData(start_date=start, end_date=end, usd_rate=usd_rate)

    invoices = list(
        filter_by_dates(Invoice.objects.select_related("issuer", "customer"), start, end).order_by(
            "-date", "-id"
        )
    )
    expenses = list(
        filter_by_dates(Expense.objects.select_related("user"), start, end).order_by("-date", "-id")
    )
    consumed = list(
        filter_by_dates(
            InventoryTransaction.objects.select_related("stone").filter(type="consume"), start, end
        ).order_by("-date", "-id")
    )
    payments = list(filter_by_dates(CustomerPayment.objects.select_related("invoice"), start, end))

    data.invoices, data.expenses = invoices, expenses
    data.total_sales_amount = sum(i.total_price for i in invoices)
    data.total_pieces_sold = to_toman(sum((i.quantity for i in invoices), Decimal(0)))
    data.total_expenses = sum(e.amount for e in expenses)

    for t in consumed:
        cost = to_toman(t.quantity_box * t.stone.price_per_box_usd * usd_rate)
        data.stone_consumptions.append(
            {
                "stone": t.stone.name,
                "date": t.date,
                "quantity": t.quantity_box,
                "price_usd": t.stone.price_per_box_usd,
                "cost_toman": cost,
            }
        )
    data.total_stone_cost = sum(row["cost_toman"] for row in data.stone_consumptions)
    data.net_profit = data.total_sales_amount - data.total_stone_cost - data.total_expenses

    # ---- per user
    users = {u.id: _new_user_bucket(u.username) for u in get_user_model().objects.order_by("id")}

    def bucket(user_id):
        if user_id not in users:
            users[user_id] = _new_user_bucket(UNKNOWN_USER)
        return users[user_id]

    customers = {}
    for invoice in invoices:
        user = bucket(invoice.issuer_id)
        user["total_debt"] += invoice.remaining_debt
        if invoice.payment_type == Invoice.CHECK:
            user["check_count"] += 1
            user["checks"].append({"date": invoice.check_due_date, "note": invoice.note or "—"})

        entry = customers.setdefault(
            invoice.customer_id,
            {
                "name": invoice.customer.name,
                "invoices": [],
                "total_quantity": 0,
                "total_paid": 0,
                "total_debt": 0,
            },
        )
        entry["invoices"].append(invoice)
        entry["total_quantity"] += invoice.quantity
        entry["total_paid"] += invoice.amount_paid
        entry["total_debt"] += invoice.remaining_debt

    for payment in payments:
        user = bucket(payment.received_by_id)
        if payment.invoice_id and payment.invoice.issuer_id == payment.received_by_id:
            user["invoice_received"] += payment.amount
        else:
            user["manual_received"] += payment.amount

    for user in users.values():
        user["net_received"] = user["invoice_received"] + user["manual_received"]

    data.customers_data = customers
    data.users_data = users
    data.total_received = sum(u["net_received"] for u in users.values())
    data.total_unpaid = sum(u["total_debt"] for u in users.values())
    return data


def create_report(start, end, usd_rate, created_by):
    """Persist a snapshot row for the period (history of reports that were generated)."""
    data = build_report(start, end, usd_rate)
    return FinancialReport.objects.create(
        start_date=start,
        end_date=end,
        usd_rate=usd_rate,
        total_pieces_sold=data.total_pieces_sold,
        total_sales_amount=data.total_sales_amount,
        total_stone_cost=data.total_stone_cost,
        total_expenses=data.total_expenses,
        net_profit=data.net_profit,
        created_by=created_by,
    )


def user_summaries(start=None, end=None):
    """Per-user rows for the statistics page, built with a constant number of queries."""
    invoices = filter_by_dates(Invoice.objects.select_related("customer"), start, end).order_by(
        "-date", "-id"
    )
    expenses = filter_by_dates(Expense.objects.all(), start, end).order_by("-date", "-id")
    payments = filter_by_dates(CustomerPayment.objects.all(), start, end)

    invoices_by_user, expenses_by_user, received_by_user = {}, {}, {}
    for invoice in invoices:
        invoices_by_user.setdefault(invoice.issuer_id, []).append(invoice)
    for expense in expenses:
        expenses_by_user.setdefault(expense.user_id, []).append(expense)
    for payment in payments:
        received_by_user[payment.received_by_id] = (
            received_by_user.get(payment.received_by_id, 0) + payment.amount
        )

    rows = []
    for user in get_user_model().objects.order_by("id"):
        user_invoices = invoices_by_user.get(user.id, [])
        user_expenses = expenses_by_user.get(user.id, [])
        checks = [i for i in user_invoices if i.payment_type == Invoice.CHECK]
        rows.append(
            {
                "user": user,
                "net_received": received_by_user.get(user.id, 0),
                "total_expenses": sum(e.amount for e in user_expenses),
                "check_count": len(checks),
                "checks": [{"date": i.check_due_date, "note": i.note or "—"} for i in checks],
                "invoices": user_invoices,
                "expenses": user_expenses,
            }
        )
    return rows
