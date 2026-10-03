"""Display filters for the redesigned UI: Persian digits, Toman amounts, Jalali dates."""

import datetime
from decimal import Decimal, InvalidOperation

import jdatetime
from django import template

from core.utils import to_toman

register = template.Library()

_TO_PERSIAN = str.maketrans("0123456789,.", "۰۱۲۳۴۵۶۷۸۹٬٫")
JALALI_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]  # fmt: skip


def _to_decimal(value):
    try:
        number = Decimal(str(value).replace(",", "").replace("٬", "").strip())
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


@register.filter
def fadigits(value):
    """Latin digits (and , .) -> Persian digits and separators. None -> ''."""
    if value is None:
        return ""
    return str(value).translate(_TO_PERSIAN)


@register.filter
def toman(value):
    """1234567 -> ۱٬۲۳۴٬۵۶۷ (whole Toman, thousands separators, Persian digits)."""
    number = _to_decimal(value)
    if number is None:
        return value if value is not None else ""
    return fadigits(f"{to_toman(number):,}")


@register.filter
def qty(value):
    """Quantities: 2.50 -> ۲٫۵, 3.00 -> ۳ (no float, trailing zeros dropped)."""
    number = _to_decimal(value)
    if number is None:
        return value if value is not None else ""
    text = f"{number.normalize():f}"
    return fadigits(text)


@register.filter
def jdate(value, pattern="%Y/%m/%d"):
    """Date (Jalali or Gregorian) -> Persian-digit Jalali string, e.g. ۱۴۰۴/۰۷/۱۱."""
    if not value:
        return ""
    try:
        if isinstance(value, datetime.datetime):
            value = value.date()
        if isinstance(value, datetime.date):
            value = jdatetime.date.fromgregorian(date=value)
        return fadigits(value.strftime(pattern))
    except (AttributeError, ValueError, TypeError):
        return fadigits(value)


@register.filter
def jmonth(value):
    """Jalali month number (1-12) -> name; anything else -> ''."""
    try:
        number = int(value)
    except (ValueError, TypeError):
        return ""
    return JALALI_MONTHS[number - 1] if 1 <= number <= 12 else ""


@register.filter
def money_class(value):
    """CSS helper: 'is-zero' when the amount is zero/empty, else ''."""
    number = _to_decimal(value)
    return "is-zero" if not number else ""


@register.filter
def toman_dash(value):
    """Like `toman`, but zero/empty shows a muted dash (a Persian zero reads as a dot)."""
    number = _to_decimal(value)
    if number is None or not number:
        return "—"
    return toman(value)
