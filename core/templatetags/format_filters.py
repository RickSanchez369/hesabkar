from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def smart_round(value):
    """Whole numbers lose their '.0'; others are rounded to one decimal (half up, no float)."""
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return value
    if not number.is_finite():
        return value
    if number == number.to_integral_value():
        return int(number)
    return number.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
