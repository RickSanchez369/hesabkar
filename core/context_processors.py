"""Template context shared by every page: navigation, today's Jalali date, brand."""

import jdatetime
from django.urls import reverse

APP_NAME = "حساب کارگاه"

# (key, url name, label, icon). The "key" is what a page highlights as active.
NAV_ITEMS = [
    ("home", "home", "داشبورد", "home", "دفتر"),
    ("invoices", "invoices", "فاکتورها", "doc", "دفتر"),
    ("customers", "customers", "مشتریان", "users", "کارگاه"),
    ("inventory", "inventory", "انبار سنگ", "box", "کارگاه"),
    ("expenses", "expenses", "هزینه‌ها", "wallet", "کارگاه"),
    ("financial", "financial", "گزارش مالی", "chart", "گزارش"),
    ("user_report", "user_report", "آمار کاربران", "pulse", "گزارش"),
]

# Pages that belong to a nav entry although their url name differs.
NAV_ALIASES = {"financial_export": "financial"}


def ui(request):
    match = getattr(request, "resolver_match", None)
    url_name = match.url_name if match else None
    current = NAV_ALIASES.get(url_name, url_name)
    return {
        "app_name": APP_NAME,
        "nav_items": [
            {
                "key": key,
                "url": reverse(name),
                "label": label,
                "icon": icon,
                "group": group,
                "active": key == current,
            }
            for key, name, label, icon, group in NAV_ITEMS
        ],
        "current_nav": current,
        "jalali_today": jdatetime.date.today(),
    }
