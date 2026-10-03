from decimal import Decimal

import jdatetime
import pytest
from django.core.exceptions import ValidationError
from hypothesis import given
from hypothesis import strategies as st

from core.utils import normalize_digits, parse_decimal, parse_jalali_date, parse_money, to_toman


class TestNormalizeDigits:
    def test_persian_digits(self):
        assert normalize_digits("۱۲۳۴۵۶۷۸۹۰") == "1234567890"

    def test_arabic_indic_digits(self):
        assert normalize_digits("٠١٢٣٤٥٦٧٨٩") == "0123456789"

    def test_mixed_and_separators(self):
        assert normalize_digits("۱٬۲۳۴/۵") == "1,234/5"

    def test_plain_ascii_untouched(self):
        assert normalize_digits("abc 123") == "abc 123"

    def test_none_is_empty(self):
        assert normalize_digits(None) == ""


class TestParseMoney:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("0", 0),
            ("1000", 1000),
            ("1,234,567", 1234567),
            ("۱,۲۰۰", 1200),
            ("۱٬۲۰۰", 1200),
            (" 5 ", 5),
            ("", 0),
            (None, 0),
        ],
    )
    def test_valid(self, raw, expected):
        assert parse_money(raw) == expected

    @pytest.mark.parametrize("raw", ["abc", "-5", "1.5", "1e3", "12 34", "--1", "۱۲abc", "١٢.٥"])
    def test_invalid(self, raw):
        with pytest.raises(ValidationError):
            parse_money(raw)

    def test_required_rejects_empty(self):
        with pytest.raises(ValidationError):
            parse_money("", required=True)

    def test_upper_bound(self):
        with pytest.raises(ValidationError):
            parse_money("9" * 20)

    @given(st.integers(min_value=0, max_value=10**12))
    def test_roundtrip_with_commas(self, n):
        assert parse_money(f"{n:,}") == n

    @given(st.integers(min_value=0, max_value=10**12))
    def test_roundtrip_persian(self, n):
        persian = str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        assert parse_money(persian) == n


class TestParseDecimal:
    def test_valid(self):
        assert parse_decimal("2.5") == Decimal("2.5")
        assert parse_decimal("۲٫۵") == Decimal("2.5")
        assert parse_decimal("1,000.25") == Decimal("1000.25")

    @pytest.mark.parametrize("raw", ["abc", "NaN", "Infinity", "1e400", "--1"])
    def test_invalid(self, raw):
        with pytest.raises(ValidationError):
            parse_decimal(raw)

    def test_empty_required(self):
        with pytest.raises(ValidationError):
            parse_decimal("", required=True)

    def test_empty_optional_returns_default(self):
        assert parse_decimal("", default=Decimal("0")) == Decimal("0")


class TestParseJalaliDate:
    @pytest.mark.parametrize(
        "raw", ["1404/07/11", "1404-07-11", "۱۴۰۴/۰۷/۱۱", "۱۴۰۴-۷-۱۱", " 1404/7/11 "]
    )
    def test_valid_jalali(self, raw):
        assert parse_jalali_date(raw) == jdatetime.date(1404, 7, 11)

    def test_gregorian_year_is_converted(self):
        assert parse_jalali_date("2025-10-03") == jdatetime.date.fromgregorian(
            day=3, month=10, year=2025
        )

    @pytest.mark.parametrize(
        "raw", ["", "abc", "1404/13/01", "1404/02/32", "1404/07", "1404//07/11", "0/0/0"]
    )
    def test_invalid(self, raw):
        with pytest.raises(ValidationError):
            parse_jalali_date(raw)

    def test_none_invalid(self):
        with pytest.raises(ValidationError):
            parse_jalali_date(None)

    def test_esfand_30_only_in_leap_year(self):
        assert parse_jalali_date("1403/12/30") == jdatetime.date(1403, 12, 30)
        with pytest.raises(ValidationError):
            parse_jalali_date("1404/12/30")

    @given(
        st.dates(
            min_value=__import__("datetime").date(1900, 1, 1),
            max_value=__import__("datetime").date(2100, 1, 1),
        )
    )
    def test_roundtrip_property(self, d):
        j = jdatetime.date.fromgregorian(date=d)
        assert parse_jalali_date(f"{j.year}/{j.month}/{j.day}") == j


class TestToToman:
    @pytest.mark.parametrize(
        "value,expected",
        [
            (Decimal("0"), 0),
            (Decimal("2500"), 2500),
            (Decimal("109.89"), 110),
            (Decimal("109.5"), 110),
            (Decimal("109.49"), 109),
            (Decimal("0.5"), 1),
            (7, 7),
        ],
    )
    def test_half_up(self, value, expected):
        assert to_toman(value) == expected
