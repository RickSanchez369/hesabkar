"""Input normalisation and money helpers shared by forms, services and templates.

Everything that turns user text into numbers/dates lives here so that Persian digits,
thousands separators and Jalali dates are handled in exactly one place.
"""

import datetime
import re
from decimal import ROUND_HALF_UP, Decimal

import jdatetime
from django.core.exceptions import ValidationError

# Toman amounts are stored as integers. 10**12 (one trillion) is far above anything real.
MAX_MONEY = 10**12
MAX_DECIMAL_DIGITS = 12

_DIGIT_TABLE = str.maketrans(
    {
        **{ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")},
        **{ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")},
        ord("٬"): ",",  # Arabic thousands separator
        ord("٫"): ".",  # Arabic decimal separator
        ord("،"): ",",  # Persian comma
    }
)

_INT_RE = re.compile(r"^\d+$")
_DEC_RE = re.compile(r"^\d+(\.\d+)?$")
_DATE_RE = re.compile(r"^(\d{1,4})[-/](\d{1,2})[-/](\d{1,2})$")


def normalize_digits(value):
    """Persian/Arabic-Indic digits and separators -> ASCII. None -> ''."""
    if value is None:
        return ""
    return str(value).translate(_DIGIT_TABLE)


def _clean(value):
    return normalize_digits(value).strip()


def parse_money(value, *, required=False):
    """'۱,۲۰۰' -> 1200. Empty -> 0 (or error when required). Non-integers/negatives rejected."""
    text = _clean(value).replace(",", "")
    if not text:
        if required:
            raise ValidationError("مبلغ وارد نشده است.")
        return 0
    if not _INT_RE.match(text):
        raise ValidationError("مبلغ باید یک عدد صحیح و غیرمنفی باشد.")
    number = int(text)
    if number > MAX_MONEY:
        raise ValidationError("مبلغ بیش از حد بزرگ است.")
    return number


def parse_decimal(value, *, required=False, default=None):
    """'۲٫۵' -> Decimal('2.5'). Rejects negatives, exponents, NaN/Infinity."""
    text = _clean(value).replace(",", "")
    if not text:
        if required:
            raise ValidationError("مقدار وارد نشده است.")
        return default
    if not _DEC_RE.match(text) or len(text.replace(".", "")) > MAX_DECIMAL_DIGITS:
        raise ValidationError("مقدار باید یک عدد معتبر و غیرمنفی باشد.")
    return Decimal(text)


def parse_jalali_date(value):
    """'۱۴۰۴/۰۷/۱۱' or '1404-7-11' -> jdatetime.date.

    A year above 1500 is treated as Gregorian and converted (same rule as django-jalali).
    """
    text = _clean(value)
    match = _DATE_RE.match(text)
    if not match:
        raise ValidationError("تاریخ نامعتبر است (قالب درست: ۱۴۰۴/۰۷/۱۱).")
    year, month, day = (int(g) for g in match.groups())
    try:
        if year > 1500:
            return jdatetime.date.fromgregorian(date=datetime.date(year, month, day))
        return jdatetime.date(year, month, day)
    except ValueError as exc:
        raise ValidationError("تاریخ نامعتبر است.") from exc


def to_toman(value):
    """Round a Decimal/int amount to whole Toman, half up (never silently truncate)."""
    return int(Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def to_gregorian(jdate):
    """jdatetime.date -> datetime.date (used for range filters against stored dates)."""
    return jdate.togregorian()


_TO_PERSIAN = str.maketrans("0123456789,.", "۰۱۲۳۴۵۶۷۸۹٬٫")


def fa_digits(value):
    """Latin digits and separators -> Persian (for user-facing messages)."""
    return str(value).translate(_TO_PERSIAN)


def fa_money(value):
    """12345 -> ۱۲٬۳۴۵"""
    return fa_digits(f"{int(value):,}")
