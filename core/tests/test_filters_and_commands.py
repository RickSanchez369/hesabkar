import datetime
import sqlite3
from decimal import Decimal

import jdatetime
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from core.models import Customer, Invoice
from core.templatetags.dict_filters import comma, dict_get
from core.templatetags.format_filters import smart_round
from core.templatetags.jalali_filters import jformat

from .conftest import PASSWORD


class TestFilters:
    @pytest.mark.parametrize(
        "value,expected",
        [
            (1000, "1,000"),
            ("1234567", "1,234,567"),
            (Decimal("2500.00"), "2,500"),
            (Decimal("1234.5"), "1,234.5"),
            ("1,000", "1,000"),
            (0, "0"),
            ("abc", "abc"),
            (None, None),
            (Decimal("NaN"), Decimal("NaN").__class__("NaN")),
        ],
    )
    def test_comma(self, value, expected):
        got = comma(value)
        assert got == expected or (isinstance(got, Decimal) and got.is_nan())

    def test_dict_get(self):
        assert dict_get({"a": 1}, "a") == 1
        assert dict_get({"a": 1}, "b") is None
        assert dict_get(None, "a") is None
        assert dict_get([1], 0) is None

    @pytest.mark.parametrize(
        "value,expected",
        [
            (Decimal("2.00"), 2),
            (2, 2),
            ("3", 3),
            (Decimal("2.55"), Decimal("2.6")),
            (Decimal("2.54"), Decimal("2.5")),
            ("x", "x"),
        ],
    )
    def test_smart_round(self, value, expected):
        assert smart_round(value) == expected

    def test_jformat_accepts_gregorian_jalali_and_garbage(self):
        assert jformat(datetime.date(2025, 3, 21)) == "1404/01/01"
        assert jformat(jdatetime.date(1404, 1, 1)) == "1404/01/01"
        assert jformat(datetime.datetime(2025, 3, 21, 10, 0)) == "1404/01/01"
        assert jformat(None) == ""
        assert jformat("hello") == "hello"
        assert jformat(jdatetime.date(1404, 1, 1), "%d-%m-%Y") == "01-01-1404"


@pytest.mark.django_db
class TestLoginThrottle:
    def attempt(self, client, password):
        return client.post(reverse("login"), {"username": "ali", "password": password})

    def test_locks_after_five_failures_even_with_right_password(self, client, user):
        for _ in range(5):
            assert self.attempt(client, "wrong").status_code == 200
        resp = self.attempt(client, PASSWORD)
        assert resp.status_code == 200 and "تلاش‌های ناموفق" in resp.content.decode()

    def test_four_failures_then_success_resets(self, client, user):
        for _ in range(4):
            self.attempt(client, "wrong")
        assert self.attempt(client, PASSWORD).status_code == 302
        client.post(reverse("logout"))
        for _ in range(4):
            self.attempt(client, "wrong")
        assert self.attempt(client, PASSWORD).status_code == 302

    def test_lockout_is_per_username(self, client, user, other_user):
        for _ in range(5):
            self.attempt(client, "wrong")
        resp = client.post(reverse("login"), {"username": "sara", "password": PASSWORD})
        assert resp.status_code == 302


@pytest.mark.django_db
class TestPages:
    def test_404_page_is_persian(self, auth_client):
        resp = auth_client.get("/definitely-not-here/")
        assert resp.status_code == 404 and "صفحه" in resp.content.decode()

    def test_logout_form_in_navigation(self, auth_client):
        body = auth_client.get(reverse("home")).content.decode()
        assert 'action="' + reverse("logout") + '"' in body


@pytest.mark.django_db
class TestBackupCommand:
    def test_writes_valid_copy_and_prunes(self, tmp_path, customer):
        for _ in range(3):
            call_command("backup", dir=str(tmp_path), keep=2)
            (tmp_path / "backup-20000101-0000.sqlite3").write_bytes(b"x")  # older stray copy
        files = sorted(p.name for p in tmp_path.glob("backup-*.sqlite3"))
        assert len(files) == 2
        newest = tmp_path / sorted(files)[-1]
        con = sqlite3.connect(newest)
        try:
            assert con.execute("select count(*) from core_customer").fetchone()[0] == 1
        finally:
            con.close()

    def test_rejects_bad_keep(self, tmp_path):
        with pytest.raises(CommandError):
            call_command("backup", dir=str(tmp_path), keep=0)


@pytest.mark.django_db
class TestSeedDemo:
    def test_seeds_consistent_demo_data(self):
        call_command("seed_demo")
        assert Customer.objects.count() >= 8 and Invoice.objects.count() >= 20
        for inv in Invoice.objects.all():
            assert inv.remaining_debt == inv.total_price - inv.amount_paid
        call_command("seed_demo")  # idempotent
        assert Customer.objects.count() >= 8

    def test_refuses_to_run_with_real_looking_data_unless_forced(self, customer):
        with pytest.raises(CommandError):
            call_command("seed_demo")
