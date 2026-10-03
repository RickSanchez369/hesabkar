import datetime
from decimal import Decimal

import jdatetime
import pytest
from django.template import Context, Template

from core.templatetags.ui import fadigits, jdate, jmonth, money_class, qty, toman, toman_dash


@pytest.mark.parametrize(
    "value,expected",
    [
        (0, "۰"),
        (1234567, "۱٬۲۳۴٬۵۶۷"),
        ("1234567", "۱٬۲۳۴٬۵۶۷"),
        (Decimal("2500.00"), "۲٬۵۰۰"),
        ("1,000", "۱٬۰۰۰"),
        ("۱٬۰۰۰", "۱٬۰۰۰"),
        (Decimal("0.5"), "۱"),
        (Decimal("0.49"), "۰"),
        (-5000, "-۵٬۰۰۰"),
        ("abc", "abc"),
        (None, ""),
    ],
)
def test_toman(value, expected):
    assert toman(value) == expected


def test_toman_leaves_nan_untouched():
    assert toman("NaN") == "NaN"


@pytest.mark.parametrize(
    "value,expected",
    [(Decimal("2.50"), "۲٫۵"), (Decimal("3.00"), "۳"), ("0.33", "۰٫۳۳"), (5, "۵"), ("x", "x")],
)
def test_qty(value, expected):
    assert qty(value) == expected


def test_fadigits():
    assert fadigits("INV12 · 1,250.5") == "INV۱۲ · ۱٬۲۵۰٫۵"
    assert fadigits(None) == ""


def test_jdate_accepts_jalali_gregorian_datetime():
    assert jdate(jdatetime.date(1404, 7, 11)) == "۱۴۰۴/۰۷/۱۱"
    assert jdate(datetime.date(2025, 3, 21)) == "۱۴۰۴/۰۱/۰۱"
    assert jdate(datetime.datetime(2025, 3, 21, 8, 0)) == "۱۴۰۴/۰۱/۰۱"
    assert jdate(None) == ""
    assert jdate(jdatetime.date(1404, 7, 11), "%d %B") != ""


def test_jmonth():
    assert jmonth(7) == "مهر"
    assert jmonth(0) == "" and jmonth(13) == "" and jmonth("x") == ""


def test_money_class():
    assert money_class(0) == "is-zero" and money_class("") == "is-zero"
    assert money_class(5) == ""


def test_filters_work_in_templates():
    out = Template("{% load ui %}{{ a|toman }}|{{ b|qty }}|{{ c|jdate }}").render(
        Context({"a": 12000, "b": Decimal("1.50"), "c": jdatetime.date(1404, 1, 5)})
    )
    assert out == "۱۲٬۰۰۰|۱٫۵|۱۴۰۴/۰۱/۰۵"


@pytest.mark.parametrize(
    "value,expected", [(0, "—"), ("", "—"), (None, "—"), (1500, "۱٬۵۰۰"), ("abc", "—")]
)
def test_toman_dash(value, expected):
    assert toman_dash(value) == expected
