import datetime

import jdatetime
from django import template

register = template.Library()


@register.filter
def jformat(value, date_format="%Y/%m/%d"):
    """Format a date (Jalali or Gregorian) as a Jalali string; falls back to str(value)."""
    if not value:
        return ""
    try:
        if isinstance(value, datetime.datetime):
            value = value.date()
        if isinstance(value, datetime.date):
            value = jdatetime.date.fromgregorian(date=value)
        return value.strftime(date_format)
    except (AttributeError, ValueError, TypeError):
        return str(value)
