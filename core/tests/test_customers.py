from unittest import mock

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from core.models import Customer, CustomerPayment, Invoice

from .conftest import jdate, make_invoice
from .helpers import errors, has_msg


def url():
    return reverse("customers")


@pytest.mark.django_db
class TestCustomerCrud:
    def test_add_customer(self, auth_client):
        resp = auth_client.post(
            url(), {"add_customer": "1", "name": "رضا", "phone": "0912", "address": "کرج"}
        )
        assert resp.status_code == 302 and resp.url == url()
        c = Customer.objects.get(name="رضا")
        assert (c.phone, c.address) == ("0912", "کرج")
        assert has_msg(resp, "success")

    def test_add_customer_phone_optional(self, auth_client):
        auth_client.post(url(), {"add_customer": "1", "name": "بدون تلفن"})
        assert Customer.objects.filter(name="بدون تلفن").exists()

    @pytest.mark.parametrize("data", [{"name": ""}, {"name": "   "}, {}])
    def test_add_customer_requires_name(self, auth_client, data):
        resp = auth_client.post(url(), {"add_customer": "1", **data})
        assert resp.status_code == 302
        assert Customer.objects.count() == 0
        assert errors(resp)

    def test_edit_customer(self, auth_client, customer):
        resp = auth_client.post(
            url(),
            {
                "edit_customer": "1",
                "customer_id": customer.id,
                "name": "نام جدید",
                "phone": "1",
                "address": "x",
            },
        )
        assert resp.status_code == 302
        customer.refresh_from_db()
        assert customer.name == "نام جدید"

    def test_edit_customer_requires_name(self, auth_client, customer):
        resp = auth_client.post(
            url(), {"edit_customer": "1", "customer_id": customer.id, "name": ""}
        )
        assert errors(resp)
        customer.refresh_from_db()
        assert customer.name == "مشتری نمونه"

    @pytest.mark.parametrize("cid", ["999999", "abc", ""])
    def test_edit_unknown_customer_404(self, auth_client, cid):
        resp = auth_client.post(url(), {"edit_customer": "1", "customer_id": cid, "name": "x"})
        assert resp.status_code == 404

    def test_search(self, auth_client, customer):
        Customer.objects.create(name="دیگری", phone="1")
        resp = auth_client.get(url(), {"q": "نمونه"})
        names = [d["customer"].name for d in resp.context["customer_data"]]
        assert names == ["مشتری نمونه"]

    def test_listing_totals_and_context(self, auth_client, customer, design, stone, user):
        make_invoice(customer, design, stone, user, number="INV1", total=1000, paid=400)
        make_invoice(customer, design, stone, user, number="INV2", total=500, paid=0)
        resp = auth_client.get(url())
        row = resp.context["customer_data"][0]
        assert (row["total_invoice"], row["total_paid"], row["total_debt"]) == (1500, 400, 1100)
        assert len(resp.context["invoices_by_customer"][customer.id]) == 2
        assert list(resp.context["users"])

    def test_listing_has_bounded_query_count(
        self, auth_client, design, stone, user, django_assert_max_num_queries
    ):
        for i in range(12):
            c = Customer.objects.create(name=f"c{i}", phone="1")
            make_invoice(c, design, stone, user, number=f"INV{i + 1}", total=100)
        with django_assert_max_num_queries(14):
            assert auth_client.get(url()).status_code == 200

    def test_xss_in_customer_name_is_escaped(self, auth_client, design, stone, user):
        c = Customer.objects.create(name="<script>alert(1)</script>", phone="1")
        make_invoice(c, design, stone, user, total=100)
        body = auth_client.get(url()).content.decode()
        assert "<script>alert(1)</script>" not in body
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body


@pytest.mark.django_db
class TestPayments:
    def payload(self, customer, user, amount, **extra):
        data = {
            "add_payment": "1",
            "customer_id": customer.id,
            "received_by": user.id,
            "payment_amount": str(amount),
            "date": "1404/07/20",
        }
        data.update(extra)
        return data

    def two_invoices(self, customer, design, stone, user):
        a = make_invoice(
            customer, design, stone, user, number="INV1", total=1000, paid=0, date=jdate(1404, 7, 1)
        )
        b = make_invoice(
            customer, design, stone, user, number="INV2", total=500, paid=0, date=jdate(1404, 7, 2)
        )
        return a, b

    def test_pays_oldest_invoice_first_and_links_payments(
        self, auth_client, customer, design, stone, user
    ):
        a, b = self.two_invoices(customer, design, stone, user)
        resp = auth_client.post(url(), self.payload(customer, user, 1200))
        assert resp.status_code == 302 and has_msg(resp, "success")
        a.refresh_from_db()
        b.refresh_from_db()
        assert (a.amount_paid, a.remaining_debt) == (1000, 0)
        assert (b.amount_paid, b.remaining_debt) == (200, 300)
        rows = {p.invoice_id: p for p in CustomerPayment.objects.filter(customer=customer)}
        assert rows[a.id].amount == 1000 and rows[b.id].amount == 200
        assert all(p.received_by == user and p.user == user for p in rows.values())
        assert str(rows[a.id].date) == str(jdate(1404, 7, 20))

    def test_exact_full_payment(self, auth_client, customer, design, stone, user):
        a, b = self.two_invoices(customer, design, stone, user)
        auth_client.post(url(), self.payload(customer, user, 1500))
        a.refresh_from_db()
        b.refresh_from_db()
        assert a.remaining_debt == 0 and b.remaining_debt == 0

    def test_tiebreak_same_date_is_deterministic(self, auth_client, customer, design, stone, user):
        a = make_invoice(
            customer, design, stone, user, number="INV1", total=100, date=jdate(1404, 7, 1)
        )
        b = make_invoice(
            customer, design, stone, user, number="INV2", total=100, date=jdate(1404, 7, 1)
        )
        auth_client.post(url(), self.payload(customer, user, 100))
        a.refresh_from_db()
        b.refresh_from_db()
        assert (a.remaining_debt, b.remaining_debt) == (0, 100)

    def test_customer_totals_updated(self, auth_client, customer, design, stone, user):
        self.two_invoices(customer, design, stone, user)
        auth_client.post(url(), self.payload(customer, user, 700))
        customer.refresh_from_db()
        assert customer.total_paid == 700 and customer.total_debt == 800

    def test_overpayment_rejected(self, auth_client, customer, design, stone, user):
        a, _ = self.two_invoices(customer, design, stone, user)
        resp = auth_client.post(url(), self.payload(customer, user, 1501))
        assert errors(resp)
        a.refresh_from_db()
        assert a.amount_paid == 0 and CustomerPayment.objects.count() == 0

    @pytest.mark.parametrize("amount", ["0", "-5", "abc", "", "1.5", "99999999999999999999"])
    def test_invalid_amount_rejected_without_500(
        self, auth_client, customer, design, stone, user, amount
    ):
        self.two_invoices(customer, design, stone, user)
        resp = auth_client.post(url(), self.payload(customer, user, amount))
        assert resp.status_code == 302 and errors(resp)
        assert CustomerPayment.objects.count() == 0

    def test_missing_amount_key(self, auth_client, customer, user):
        data = self.payload(customer, user, 1)
        del data["payment_amount"]
        resp = auth_client.post(url(), data)
        assert resp.status_code == 302 and errors(resp)

    def test_bad_date_rejected(self, auth_client, customer, design, stone, user):
        self.two_invoices(customer, design, stone, user)
        resp = auth_client.post(url(), self.payload(customer, user, 100, date="1404/15/40"))
        assert errors(resp) and CustomerPayment.objects.count() == 0

    def test_persian_digits_and_commas(self, auth_client, customer, design, stone, user):
        a, _ = self.two_invoices(customer, design, stone, user)
        resp = auth_client.post(url(), self.payload(customer, user, "۱,۰۰۰", date="۱۴۰۴/۰۷/۲۰"))
        assert has_msg(resp, "success")
        a.refresh_from_db()
        assert a.remaining_debt == 0

    def test_customer_without_debt(self, auth_client, customer, user):
        resp = auth_client.post(url(), self.payload(customer, user, 10))
        assert errors(resp)

    def test_unknown_customer_404(self, auth_client, user):
        assert (
            auth_client.post(
                url(),
                {
                    "add_payment": "1",
                    "customer_id": "9999",
                    "received_by": user.id,
                    "payment_amount": "1",
                    "date": "1404/07/20",
                },
            ).status_code
            == 404
        )

    def test_unknown_receiver_rejected(self, auth_client, customer, design, stone, user):
        self.two_invoices(customer, design, stone, user)
        resp = auth_client.post(url(), self.payload(customer, user, 10, received_by="9999"))
        assert resp.status_code in (302, 404)
        assert CustomerPayment.objects.count() == 0

    def test_is_atomic_on_failure(self, auth_client, customer, design, stone, user):
        a, b = self.two_invoices(customer, design, stone, user)
        real_save = CustomerPayment.save
        calls = {"n": 0}

        def flaky(self, *args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("boom")
            return real_save(self, *args, **kwargs)

        with mock.patch.object(CustomerPayment, "save", flaky), pytest.raises(RuntimeError):
            auth_client.post(url(), self.payload(customer, user, 1200))
        a.refresh_from_db()
        b.refresh_from_db()
        assert (a.amount_paid, b.amount_paid) == (0, 0)
        assert CustomerPayment.objects.count() == 0

    def test_payment_does_not_touch_other_customers(
        self, auth_client, customer, design, stone, user
    ):
        other = Customer.objects.create(name="دیگر", phone="1")
        o_inv = make_invoice(other, design, stone, user, number="INV9", total=100)
        self.two_invoices(customer, design, stone, user)
        auth_client.post(url(), self.payload(customer, user, 1500))
        o_inv.refresh_from_db()
        assert o_inv.amount_paid == 0

    def test_requires_received_by_user_that_exists(
        self, auth_client, customer, design, stone, user
    ):
        other = User.objects.create_user("x", password="y")
        self.two_invoices(customer, design, stone, user)
        resp = auth_client.post(url(), self.payload(customer, user, 10, received_by=other.id))
        assert has_msg(resp, "success")
        assert CustomerPayment.objects.get().received_by == other

    def test_invoice_count_unchanged(self, auth_client, customer, design, stone, user):
        self.two_invoices(customer, design, stone, user)
        auth_client.post(url(), self.payload(customer, user, 10))
        assert Invoice.objects.count() == 2
