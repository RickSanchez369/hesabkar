from decimal import Decimal

import jdatetime
import pytest
from django.urls import reverse

from core.models import Customer, Expense, Stone
from core.services import dashboard as d

from .conftest import jdate, make_invoice, pay

TODAY = jdatetime.date(1404, 7, 11)


class TestMonthMath:
    def test_month_bounds(self):
        assert d.month_bounds(1404, 7) == (jdate(1404, 7, 1), jdate(1404, 7, 30))
        assert d.month_bounds(1404, 1) == (jdate(1404, 1, 1), jdate(1404, 1, 31))
        assert d.month_bounds(1404, 12)[1] == jdate(1404, 12, 29)
        assert d.month_bounds(1403, 12)[1] == jdate(1403, 12, 30)  # leap year

    @pytest.mark.parametrize(
        "ym,delta,expected",
        [((1404, 7), -1, (1404, 6)), ((1404, 1), -1, (1403, 12)), ((1404, 12), 1, (1405, 1)),
         ((1404, 7), -12, (1403, 7)), ((1404, 7), 0, (1404, 7))],
    )  # fmt: skip
    def test_shift_month(self, ym, delta, expected):
        assert d.shift_month(*ym, delta) == expected

    def test_delta_percent(self):
        assert d._delta_percent(150, 100) == 50
        assert d._delta_percent(50, 100) == -50
        assert d._delta_percent(10, 0) is None


@pytest.mark.django_db
class TestDashboardData:
    @pytest.fixture
    def data(self, customer, design, stone, user):
        make_invoice(
            customer,
            design,
            stone,
            user,
            number="INV1",
            total=1000,
            paid=400,
            date=jdate(1404, 7, 5),
        )
        make_invoice(
            customer,
            design,
            stone,
            user,
            number="INV2",
            total=500,
            paid=500,
            date=jdate(1404, 6, 20),
        )
        make_invoice(
            customer,
            design,
            stone,
            user,
            number="INV3",
            total=300,
            paid=0,
            date=jdate(1404, 7, 9),
            payment_type="check",
            check_due_date=jdate(1404, 7, 20),
        )
        make_invoice(
            customer,
            design,
            stone,
            user,
            number="INV4",
            total=200,
            paid=0,
            date=jdate(1404, 5, 1),
            payment_type="check",
            check_due_date=jdate(1404, 7, 1),
        )
        make_invoice(
            customer,
            design,
            stone,
            user,
            number="INV5",
            total=900,
            paid=0,
            date=jdate(1404, 5, 2),
            payment_type="check",
            check_due_date=jdate(1404, 12, 1),
        )
        pay(customer, 400, user, date=jdate(1404, 7, 5))
        pay(customer, 100, user, date=jdate(1404, 6, 5))
        Expense.objects.create(date=jdate(1404, 7, 2), user=user, amount=70)
        Expense.objects.create(date=jdate(1404, 6, 2), user=user, amount=50)
        return d.build_dashboard(TODAY)

    def test_kpis(self, data):
        k = data["kpis"]
        assert (k["sales"], k["expenses"], k["received"]) == (1300, 70, 400)
        assert k["debt"] == 600 + 300 + 200 + 900
        assert k["sales_delta"] == 160 and k["expenses_delta"] == 40 and k["received_delta"] == 300
        assert k["previous"] == {"sales": 500, "expenses": 50, "received": 100}

    def test_series_has_six_months_oldest_first(self, data):
        months = [(row["year"], row["month"]) for row in data["series"]]
        assert months == [(1404, 2), (1404, 3), (1404, 4), (1404, 5), (1404, 6), (1404, 7)]
        assert data["series"][-1]["sales"] == 1300 and data["series"][-2]["sales"] == 500
        assert data["series"][3]["sales"] == 1100  # INV4 + INV5 in Mordad

    def test_checks_due_window_and_overdue(self, data):
        rows = data["checks_due"]
        assert [r["invoice"].invoice_number for r in rows] == ["INV4", "INV3"]
        assert rows[0]["days_left"] == -10 and rows[1]["days_left"] == 9
        assert rows[1]["amount"] == 300

    def test_top_debtors_ordered(self, data, customer):
        other = Customer.objects.create(name="کم‌بدهی", phone="1")
        assert d.top_debtors()[0] == customer
        assert other not in d.top_debtors()

    def test_recent_invoices(self, data):
        numbers = [i.invoice_number for i in data["recent_invoices"]]
        assert numbers == ["INV3", "INV1", "INV2", "INV5", "INV4"]


@pytest.mark.django_db
class TestChecksEdgeCases:
    def test_paid_check_is_not_listed(self, invoice):
        invoice.payment_type = "check"
        invoice.check_due_date = jdate(1404, 7, 15)
        invoice.amount_paid = invoice.total_price
        invoice.save()
        assert d.checks_due(TODAY) == []

    def test_unpaid_check_is_listed(self, invoice):
        invoice.payment_type = "check"
        invoice.check_due_date = jdate(1404, 7, 15)
        invoice.save()
        assert [r["days_left"] for r in d.checks_due(TODAY)] == [4]

    def test_check_without_due_date_is_ignored(self, invoice):
        invoice.payment_type = "check"
        invoice.save()
        assert d.checks_due(TODAY) == []


@pytest.mark.django_db
class TestLowStockAndEmpty:
    def test_low_stock(self):
        Stone.objects.create(name="a", price_per_box_usd=1, stock_box=Decimal("3"))
        Stone.objects.create(name="b", price_per_box_usd=1, stock_box=Decimal("5"))
        Stone.objects.create(name="c", price_per_box_usd=1, stock_box=Decimal("5.01"))
        assert [s.name for s in d.low_stock()] == ["a", "b"]

    def test_empty_database(self):
        data = d.build_dashboard(TODAY)
        assert data["kpis"]["sales"] == 0 and data["kpis"]["debt"] == 0
        assert data["kpis"]["sales_delta"] is None
        assert data["checks_due"] == [] and data["top_debtors"] == [] and len(data["series"]) == 6

    def test_year_boundary(self):
        data = d.build_dashboard(jdatetime.date(1404, 1, 15))
        assert (data["series"][0]["year"], data["series"][0]["month"]) == (1403, 8)

    def test_home_view_exposes_dashboard(self, auth_client, invoice):
        resp = auth_client.get(reverse("home"))
        assert resp.status_code == 200
        assert all(key in resp.context for key in ("dashboard", "latest_invoices", "stones"))
        assert resp.context["dashboard"]["kpis"]["debt"] == 1000

    def test_home_query_count_bounded(self, auth_client, invoice, django_assert_max_num_queries):
        with django_assert_max_num_queries(40):
            auth_client.get(reverse("home"))


class TestChartGeometry:
    SERIES = [
        {"year": 1404, "month": m, "sales": s * 1_000_000, "expenses": e * 1_000_000}
        for m, s, e in [(2, 31, 5), (3, 38, 6), (4, 29, 7), (5, 44, 5), (6, 41, 6), (7, 48, 6)]
    ]

    def chart(self, **over):
        args = dict(width=660, height=262, bar_sales=26, bar_expense=14)
        args.update(over)
        return d.chart_geometry(self.SERIES, **args)

    def test_axis_is_nice_and_covers_max(self):
        grid = self.chart()["grid"]
        assert [g["label"] for g in grid] == ["0", "10", "20", "30", "40", "50"]
        assert grid[0]["y"] > grid[-1]["y"]  # zero line is lower on screen

    def test_current_month_is_leftmost_and_oldest_rightmost(self):
        groups = self.chart()["groups"]
        assert groups[-1]["current"] and not groups[0]["current"]
        assert groups[-1]["center"] < groups[0]["center"]

    def test_bar_heights_are_proportional_and_inside_plot(self):
        chart = self.chart()
        top = chart["grid"][-1]["y"]
        for group in chart["groups"]:
            for bar in (group["sales"], group["expense"]):
                assert bar["y"] >= top - 0.1
                assert bar["y"] + bar["h"] == pytest.approx(chart["baseline"], abs=0.2)
        biggest = chart["groups"][-1]["sales"]["h"]
        smallest = chart["groups"][2]["sales"]["h"]
        assert biggest / smallest == pytest.approx(48 / 29, rel=0.02)

    def test_labels(self):
        group = self.chart()["groups"][-1]
        assert (group["sales"]["label"], group["expense"]["label"]) == ("48", "6")

    def test_small_values_use_decimals_and_all_zero_is_safe(self):
        tiny = [{"year": 1404, "month": 1, "sales": 4_500_000, "expenses": 0}]
        chart = d.chart_geometry(tiny, width=360, height=244, bar_sales=15, bar_expense=8)
        assert chart["groups"][0]["sales"]["label"] == "4.5"
        zero = [{"year": 1404, "month": 1, "sales": 0, "expenses": 0}]
        assert d.chart_geometry(zero, width=360, height=244, bar_sales=15, bar_expense=8)["grid"]


@pytest.mark.django_db
def test_dashboard_has_charts_and_month_progress():
    data = d.build_dashboard(TODAY)
    assert data["chart_lg"]["width"] == 660 and data["chart_sm"]["width"] == 360
    assert data["month_progress"] == {"day": 11, "days": 30}
