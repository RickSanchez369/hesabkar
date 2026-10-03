"""View package. `core.urls` refers to these names; each module owns one area of the app."""

from .auth import login_view, logout_view
from .backup import download_backup
from .customers import ajax_customer_search, customer_list
from .expenses import expense_list
from .home import home_view
from .inventory import inventory_list
from .invoices import invoice_edit, invoice_list, invoice_new
from .reports import export_financial_report_docx, financial_report, user_report

__all__ = [
    "ajax_customer_search",
    "customer_list",
    "download_backup",
    "expense_list",
    "export_financial_report_docx",
    "financial_report",
    "home_view",
    "inventory_list",
    "invoice_edit",
    "invoice_list",
    "invoice_new",
    "login_view",
    "logout_view",
    "user_report",
]
