import io
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from docx import Document

from core.models import CustomerPayment, Expense, FinancialReport

from .conftest import buy, consume, jdate, make_invoice, pay
from .helpers import errors


def url():
    return reverse("financial")


def post_report(client, **over):
    data = {"start_date": "1404/07/01", "end_date": "1404/07/30", "usd_rate": "100,000"}
    data.update(over)
    return client.post(url(), data)


@pytest.fixture
def world(customer, design, stone, user, other_user):
    """Two invoices in range, one outside; expense; stone consumption."""
    a = make_invoice(
        customer,
        design,
        stone,
        user,
        number="INV1",
        total=10000,
        paid=4000,
        quantity="2",
        date=jdate(1404, 7, 5),
    )
    b = make_invoice(
        customer,
        design,
        stone,
        other_user,
        number="INV2",
        total=5000,
        paid=0,
        quantity="1",
        date=jdate(1404, 7, 20),
        payment_type="check",
        check_due_date=jdate(1404, 9, 1),
        note="چک صادرات",
    )
    make_invoice(
        customer, design, stone, user, number="INV3", total=999999, paid=0, date=jdate(1403, 1, 1)
    )
    pay(customer, 4000, user, invoice=a, date=jdate(1404, 7, 5))
    pay(customer, 1000, other_user, invoice=None, date=jdate(1404, 7, 25), received_by=other_user)
    Expense.objects.create(date=jdate(1404, 7, 10), user=user, amount=2000, note="e")
    Expense.objects.create(date=jdate(1404, 1, 10), user=user, amount=777777)
    buy(stone, 10, jdate(1404, 7, 1))
    consume(stone, 3, jdate(1404, 7, 12))  # 3 * 10 USD * 100,000 = 3,000,000
    consume(stone, 99, jdate(1403, 1, 1))
    return {"a": a, "b": b}


@pytest.mark.django_db
class TestFinancialReport:
    def test_get_shows_form_without_creating_report(self, auth_client):
        assert auth_client.get(url()).status_code == 200
        assert FinancialReport.objects.count() == 0

    def test_post_computes_totals_and_redirects(self, auth_client, world, user):
        resp = post_report(auth_client)
        assert resp.status_code == 302
        r = FinancialReport.objects.get()
        assert resp.url == f"{url()}?report={r.id}"
        assert r.total_sales_amount == 15000
        assert r.total_pieces_sold == 3
        assert r.total_expenses == 2000
        assert r.total_stone_cost == 3_000_000
        assert r.net_profit == 15000 - 2000 - 3_000_000
        assert r.usd_rate == Decimal("100000") and r.created_by == user
        assert str(r.start_date) == str(jdate(1404, 7, 1))

    def test_report_page_after_redirect(self, auth_client, world):
        resp = post_report(auth_client)
        page = auth_client.get(resp.url)
        assert page.status_code == 200
        ctx = page.context
        assert ctx["report"].total_sales_amount == 15000
        assert set(ctx["customers_data"]) and len(ctx["expenses"]) == 1
        assert ctx["stone_consumptions"][0]["cost_toman"] == 3_000_000
        assert ctx["total_unpaid"] == 11000  # INV1 6000 + INV2 5000 (INV3 is out of range)
        assert ctx["total_received"] == 5000

    def test_user_breakdown(self, auth_client, world, user, other_user):
        resp = post_report(auth_client)
        users = auth_client.get(resp.url).context["users_data"]
        assert users[user.id]["net_received"] == 4000
        assert users[user.id]["total_debt"] == 6000
        assert users[other_user.id]["net_received"] == 1000
        assert users[other_user.id]["check_count"] == 1
        assert users[other_user.id]["checks"][0]["note"] == "چک صادرات"

    def test_refresh_does_not_create_more_reports(self, auth_client, world):
        resp = post_report(auth_client)
        for _ in range(3):
            auth_client.get(resp.url)
        assert FinancialReport.objects.count() == 1

    def test_swapped_dates_are_corrected(self, auth_client, world):
        post_report(auth_client, start_date="1404/07/30", end_date="1404/07/01")
        assert FinancialReport.objects.get().total_sales_amount == 15000

    def test_persian_digits_and_commas(self, auth_client, world):
        post_report(auth_client, start_date="۱۴۰۴/۰۷/۰۱", end_date="۱۴۰۴/۰۷/۳۰", usd_rate="۱۰۰,۰۰۰")
        assert FinancialReport.objects.get().usd_rate == Decimal("100000")

    def test_empty_period(self, auth_client):
        resp = post_report(auth_client)
        r = FinancialReport.objects.get()
        assert (r.total_sales_amount, r.net_profit) == (0, 0)
        assert auth_client.get(resp.url).status_code == 200

    def test_negative_profit_is_allowed(self, auth_client, world):
        post_report(auth_client, usd_rate="10000000")
        assert FinancialReport.objects.get().net_profit < 0

    @pytest.mark.parametrize(
        "over",
        [
            {"start_date": ""},
            {"end_date": ""},
            {"start_date": "bad"},
            {"end_date": "1404/13/50"},
            {"usd_rate": ""},
            {"usd_rate": "0"},
            {"usd_rate": "-5"},
            {"usd_rate": "abc"},
        ],
    )
    def test_invalid_input_redirects_with_error(self, auth_client, over):
        resp = post_report(auth_client, **over)
        assert resp.status_code == 302 and resp.url == url()
        assert errors(resp) and FinancialReport.objects.count() == 0

    def test_missing_keys(self, auth_client):
        resp = auth_client.post(url(), {})
        assert resp.status_code == 302 and errors(resp)

    def test_invoice_without_issuer_does_not_crash(self, auth_client, customer, design, stone):
        gone = User.objects.create_user("gone", password="x")
        inv = make_invoice(
            customer, design, stone, gone, number="INV1", total=100, date=jdate(1404, 7, 5)
        )
        gone.delete()
        inv.refresh_from_db()
        assert inv.issuer_id is None
        resp = post_report(auth_client)
        assert resp.status_code == 302 and FinancialReport.objects.count() == 1
        assert auth_client.get(resp.url).status_code == 200

    def test_unknown_report_id(self, auth_client):
        resp = auth_client.get(url(), {"report": "9999"})
        assert resp.status_code in (302, 404)

    def test_bad_report_id(self, auth_client):
        assert auth_client.get(url(), {"report": "abc"}).status_code in (200, 302, 404)

    def test_xss_in_check_note_escaped(self, auth_client, customer, design, stone, user):
        make_invoice(
            customer,
            design,
            stone,
            user,
            total=1,
            date=jdate(1404, 7, 5),
            payment_type="check",
            note="<img src=x onerror=alert(1)>",
        )
        resp = post_report(auth_client)
        body = auth_client.get(resp.url).content.decode()
        assert "<img src=x" not in body


@pytest.mark.django_db
class TestDocxExport:
    def export(self, client, **params):
        return client.get(reverse("financial_export"), params)

    def test_no_report(self, auth_client):
        resp = self.export(auth_client)
        assert resp.status_code == 302 and resp.url == url() and errors(resp)

    def test_exports_valid_docx(self, auth_client, world):
        post_report(auth_client)
        resp = self.export(auth_client)
        assert resp.status_code == 200
        assert resp["Content-Type"].endswith("wordprocessingml.document")
        doc = Document(io.BytesIO(resp.content))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert "گزارش مالی" in text
        tables = "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
        assert "مشتری نمونه" in tables and "ali" in tables

    def test_filename_is_rfc5987_encoded(self, auth_client, world):
        post_report(auth_client)
        cd = self.export(auth_client)["Content-Disposition"]
        assert cd.startswith("attachment;") and "filename*=UTF-8''" in cd
        cd.encode("ascii")  # header must be pure ASCII

    def test_selects_specific_report(self, auth_client, world):
        post_report(auth_client)
        first = FinancialReport.objects.get()
        post_report(auth_client, start_date="1404/01/01", end_date="1404/01/30")
        resp = self.export(auth_client, report=first.id)
        doc = Document(io.BytesIO(resp.content))
        tables = "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
        assert "مشتری نمونه" in tables

    def test_unknown_report_id(self, auth_client):
        assert self.export(auth_client, report="9999").status_code in (302, 404)

    def test_expense_and_creator_without_user_do_not_crash(self, auth_client, world, user):
        post_report(auth_client)
        Expense.objects.update(user=None)
        FinancialReport.objects.update(created_by=None)
        resp = self.export(auth_client)
        assert resp.status_code == 200
        Document(io.BytesIO(resp.content))

    def test_payment_by_unknown_receiver_does_not_crash(self, auth_client, world, customer):
        post_report(auth_client)
        CustomerPayment.objects.update(received_by=None)
        assert self.export(auth_client).status_code == 200

    def test_no_bullet_duplication(self, auth_client, world):
        post_report(auth_client)
        doc = Document(io.BytesIO(self.export(auth_client).content))
        assert not any(
            p.style.name.startswith("List Bullet") and p.text.startswith("•")
            for p in doc.paragraphs
        )


@pytest.mark.django_db
class TestUserReport:
    def rows(self, client, **params):
        data = client.get(reverse("user_report"), params).context["user_data"]
        return {r["user"].username: r for r in data}

    def test_totals_per_user(self, auth_client, world):
        rows = self.rows(auth_client)
        assert rows["ali"]["net_received"] == 4000
        assert rows["sara"]["net_received"] == 1000
        assert rows["ali"]["total_expenses"] == 2000 + 777777
        assert rows["sara"]["check_count"] == 1

    def test_date_filter(self, auth_client, world):
        rows = self.rows(auth_client, start_date="1404/07/01", end_date="1404/07/30")
        assert rows["ali"]["total_expenses"] == 2000
        assert len(rows["ali"]["invoices"]) == 1

    def test_received_includes_cross_user_receipts(
        self, auth_client, customer, design, stone, user, other_user
    ):
        inv = make_invoice(
            customer, design, stone, user, total=500, paid=500, date=jdate(1404, 7, 5)
        )
        pay(customer, 500, user, invoice=inv, received_by=other_user, date=jdate(1404, 7, 5))
        rows = self.rows(auth_client)
        assert rows["sara"]["net_received"] == 500  # consistent with the financial report

    def test_bad_dates_ignored(self, auth_client, world):
        assert (
            auth_client.get(
                reverse("user_report"), {"start_date": "x", "end_date": "y"}
            ).status_code
            == 200
        )

    def test_swapped_dates(self, auth_client, world):
        rows = self.rows(auth_client, start_date="1404/07/30", end_date="1404/07/01")
        assert rows["ali"]["total_expenses"] == 2000

    def test_query_count_bounded(self, auth_client, world, django_assert_max_num_queries):
        with django_assert_max_num_queries(25):
            auth_client.get(reverse("user_report"))

    def test_report_uses_same_received_definition_as_financial(
        self, auth_client, world, user, other_user
    ):
        fin = auth_client.get(post_report(auth_client).url).context["users_data"]
        rows = self.rows(auth_client, start_date="1404/07/01", end_date="1404/07/30")
        assert fin[user.id]["net_received"] == rows["ali"]["net_received"]
        assert fin[other_user.id]["net_received"] == rows["sara"]["net_received"]
