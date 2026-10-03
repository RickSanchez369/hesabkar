from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def dict_get(mapping, key):
    """{{ mapping|dict_get:key }} -> mapping[key] or None (also None for non-mappings)."""
    if isinstance(mapping, Mapping):
        return mapping.get(key)
    return None


@register.filter
def comma(value):
    """Thousands separators for ints/Decimals/numeric strings; anything else is returned as is."""
    try:
        number = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return value
    if not number.is_finite():
        return value
    if number == number.to_integral_value():
        return f"{int(number):,}"
    return f"{number.normalize():,f}"
