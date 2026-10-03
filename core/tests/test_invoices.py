from decimal import Decimal

import pytest
from django.urls import reverse

from core.models import Customer, CustomerPayment, Invoice

from .conftest import jdate, make_invoice
from .helpers import errors, has_msg


def url():
    return reverse("invoices")


@pytest.fixture
def post_data(customer, design, stone, user):
    def _make(**over):
        data = {
            "add_invoice": "1",
            "date": "1404/07/11",
            "issuer": user.id,
            "customer": customer.id,
            "design": design.id,
            "stone": stone.id,
            "design_price_per_piece": "1,000",
            "quantity": "2.5",
            "discount": "0",
            "amount_paid": "0",
            "payment_type": "cash",
            "check_due_date": "",
            "note": "",
        }
        data.update(over)
        return data

    return _make


@pytest.mark.django_db
class TestAddInvoice:
    def test_basic_math_and_first_number(self, auth_client, post_data, customer):
        resp = auth_client.post(url(), post_data())
        assert resp.status_code == 302 and has_msg(resp, "success")
        inv = Invoice.objects.get()
        assert inv.invoice_number == "INV1"
        assert (inv.total_price, inv.amount_paid, inv.remaining_debt) == (2500, 0, 2500)
        assert inv.customer == customer and inv.quantity == Decimal("2.50")
        assert str(inv.date) == str(jdate(1404, 7, 11))
        assert CustomerPayment.objects.count() == 0

    def test_discount_applied(self, auth_client, post_data):
        auth_client.post(url(), post_data(discount="500"))
        assert Invoice.objects.get().total_price == 2000

    def test_rounding_half_up_not_truncation(self, auth_client, post_data):
        auth_client.post(url(), post_data(design_price_per_piece="333", quantity="0.33"))
        assert Invoice.objects.get().total_price == 110  # 109.89 -> 110

    def test_payment_creates_linked_receipt(self, auth_client, post_data, customer, user):
        auth_client.post(url(), post_data(amount_paid="1,000"))
        inv = Invoice.objects.get()
        assert (inv.amount_paid, inv.remaining_debt) == (1000, 1500)
        p = CustomerPayment.objects.get()
        assert (p.invoice, p.customer, p.amount, p.received_by, p.user) == (
            inv,
            customer,
            1000,
            user,
            user,
        )
        assert str(p.date) == str(inv.date)

    def test_full_payment(self, auth_client, post_data):
        auth_client.post(url(), post_data(amount_paid="2500"))
        assert Invoice.objects.get().remaining_debt == 0

    def test_issuer_defaults_to_current_user(self, auth_client, post_data, user):
        data = post_data()
        del data["issuer"]
        auth_client.post(url(), data)
        assert Invoice.objects.get().issuer == user

    def test_payment_without_issuer_uses_current_user(self, auth_client, post_data, user):
        data = post_data(amount_paid="100")
        del data["issuer"]
        resp = auth_client.post(url(), data)
        assert resp.status_code == 302
        assert CustomerPayment.objects.get().received_by == user

    def test_new_customer_created(self, auth_client, post_data):
        data = post_data(
            customer="",
            new_customer_name="مشتری تازه",
            new_customer_phone="0911",
            new_customer_address="شیراز",
        )
        auth_client.post(url(), data)
        c = Customer.objects.get(name="مشتری تازه")
        assert (c.phone, c.address) == ("0911", "شیراز")
        assert Invoice.objects.get().customer == c

    def test_new_customer_takes_priority_over_selected(self, auth_client, post_data, customer):
        auth_client.post(url(), post_data(new_customer_name="تازه"))
        assert Invoice.objects.get().customer.name == "تازه"

    def test_new_customer_phone_optional(self, auth_client, post_data):
        auth_client.post(url(), post_data(customer="", new_customer_name="تازه"))
        assert Customer.objects.filter(name="تازه").exists()

    def test_no_customer_at_all(self, auth_client, post_data):
        resp = auth_client.post(url(), post_data(customer="", new_customer_name=""))
        assert errors(resp) and Invoice.objects.count() == 0

    def test_customer_totals_synced(self, auth_client, post_data, customer):
        auth_client.post(url(), post_data(amount_paid="1000"))
        customer.refresh_from_db()
        assert (customer.total_debt, customer.total_paid) == (1500, 1000)

    # ---- numbering -----------------------------------------------------------
    def test_sequential_numbers(self, auth_client, post_data):
        for _ in range(3):
            auth_client.post(url(), post_data())
        assert sorted(Invoice.objects.values_list("invoice_number", flat=True)) == [
            "INV1",
            "INV2",
            "INV3",
        ]

    def test_number_continues_from_max_not_last_id(
        self, auth_client, post_data, customer, design, stone, user
    ):
        make_invoice(customer, design, stone, user, number="INV7")
        make_invoice(customer, design, stone, user, number="LEGACY-X")
        auth_client.post(url(), post_data())
        assert Invoice.objects.filter(invoice_number="INV8").exists()

    def test_number_after_deleting_latest_is_not_reused_below_max(
        self, auth_client, post_data, customer, design, stone, user
    ):
        make_invoice(customer, design, stone, user, number="INV5")
        auth_client.post(url(), post_data())
        assert Invoice.objects.filter(invoice_number="INV6").exists()

    # ---- validation (nothing may be persisted on failure) ---------------------
    @pytest.mark.parametrize(
        "over",
        [
            {"discount": "9999999"},  # discount above gross
            {"amount_paid": "9999999"},  # paid more than total
            {"quantity": "0"},
            {"quantity": "-1"},
            {"quantity": "abc"},
            {"quantity": ""},
            {"design_price_per_piece": "abc"},
            {"design_price_per_piece": "-5"},
            {"date": ""},
            {"date": "1404/15/70"},
            {"date": "garbage"},
            {"design": "999999"},
            {"stone": "999999"},
            {"design": ""},
            {"stone": ""},
            {"payment_type": "bitcoin"},
            {"payment_type": ""},
            {"issuer": "999999"},
            {"check_due_date": "bad-date"},
        ],
    )
    def test_invalid_input_rejected_cleanly(self, auth_client, post_data, over):
        resp = auth_client.post(url(), post_data(**over))
        assert resp.status_code == 302
        assert errors(resp)
        assert Invoice.objects.count() == 0
        assert CustomerPayment.objects.count() == 0

    def test_invalid_input_does_not_create_orphan_customer(self, auth_client, post_data):
        resp = auth_client.post(
            url(), post_data(customer="", new_customer_name="یتیم", amount_paid="999999999")
        )
        assert errors(resp)
        assert not Customer.objects.filter(name="یتیم").exists()

    def test_missing_keys_do_not_500(self, auth_client):
        resp = auth_client.post(url(), {"add_invoice": "1"})
        assert resp.status_code == 302 and errors(resp)

    def test_persian_digits_everywhere(self, auth_client, post_data):
        resp = auth_client.post(
            url(),
            post_data(
                date="۱۴۰۴/۰۷/۱۱",
                design_price_per_piece="۱,۰۰۰",
                quantity="۲٫۵",
                discount="۱۰۰",
                amount_paid="۵۰۰",
                check_due_date="۱۴۰۴/۰۸/۰۱",
                payment_type="check",
                note="چک ملت",
            ),
        )
        assert has_msg(resp, "success")
        inv = Invoice.objects.get()
        assert (inv.total_price, inv.amount_paid, inv.payment_type) == (2400, 500, "check")
        assert str(inv.check_due_date) == str(jdate(1404, 8, 1)) and inv.note == "چک ملت"

    def test_check_due_date_with_slashes(self, auth_client, post_data):
        auth_client.post(url(), post_data(payment_type="check", check_due_date="1404/08/15"))
        assert str(Invoice.objects.get().check_due_date) == str(jdate(1404, 8, 15))

    def test_long_note_rejected(self, auth_client, post_data):
        resp = auth_client.post(url(), post_data(note="x" * 101))
        assert errors(resp) and Invoice.objects.count() == 0


@pytest.mark.django_db
class TestEditInvoice:
    def edit(self, auth_client, invoice, **over):
        data = {
            "edit_invoice": "1",
            "invoice_id": invoice.id,
            "date": "1404/07/12",
            "customer": invoice.customer_id,
            "design": invoice.design_id,
            "stone": invoice.stone_id,
            "design_price_per_piece": "2,000",
            "quantity": "3",
            "discount": "100",
            "amount_paid": "500",
            "payment_type": "cash",
            "check_due_date": "",
            "note": "n",
            "issuer": invoice.issuer_id,
        }
        data.update(over)
        return auth_client.post(url(), data)

    def test_edit_recomputes(self, auth_client, invoice):
        resp = self.edit(auth_client, invoice)
        assert resp.status_code == 302 and has_msg(resp, "success")
        invoice.refresh_from_db()
        assert (invoice.total_price, invoice.amount_paid, invoice.remaining_debt) == (
            5900,
            500,
            5400,
        )
        assert invoice.invoice_number == "INV1" and invoice.note == "n"

    def test_edit_slash_check_date(self, auth_client, invoice):
        self.edit(auth_client, invoice, payment_type="check", check_due_date="1404/09/01")
        invoice.refresh_from_db()
        assert str(invoice.check_due_date) == str(jdate(1404, 9, 1))

    def test_edit_clears_check_date(self, auth_client, invoice):
        self.edit(auth_client, invoice, payment_type="check", check_due_date="1404/09/01")
        self.edit(auth_client, invoice, payment_type="cash", check_due_date="")
        invoice.refresh_from_db()
        assert invoice.check_due_date is None

    def test_edit_unknown_invoice_404(self, auth_client, invoice):
        data = {"edit_invoice": "1", "invoice_id": "999999"}
        assert auth_client.post(url(), data).status_code == 404

    @pytest.mark.parametrize(
        "over",
        [
            {"amount_paid": "99999999"},
            {"discount": "99999999"},
            {"quantity": "0"},
            {"date": "x"},
            {"design": "999999"},
        ],
    )
    def test_edit_invalid_leaves_invoice_untouched(self, auth_client, invoice, over):
        before = (invoice.total_price, invoice.amount_paid, invoice.date)
        resp = self.edit(auth_client, invoice, **over)
        assert errors(resp)
        invoice.refresh_from_db()
        assert (invoice.total_price, invoice.amount_paid, invoice.date) == before

    def test_moving_invoice_syncs_both_customers(self, auth_client, invoice, customer):
        other = Customer.objects.create(name="دیگر", phone="1")
        customer.refresh_from_db()
        assert customer.total_debt == 1000
        self.edit(
            auth_client,
            invoice,
            customer=other.id,
            design_price_per_piece="1000",
            quantity="1",
            discount="0",
            amount_paid="0",
        )
        customer.refresh_from_db()
        other.refresh_from_db()
        assert (customer.total_debt, other.total_debt) == (0, 1000)


@pytest.mark.django_db
class TestInvoiceListing:
    def test_search_by_customer_and_number(self, auth_client, customer, design, stone, user):
        other = Customer.objects.create(name="علی‌اکبر", phone="1")
        make_invoice(customer, design, stone, user, number="INV1")
        make_invoice(other, design, stone, user, number="INV2")
        by_name = auth_client.get(url(), {"q": "علی"}).context["invoices"]
        assert [i.invoice_number for i in by_name] == ["INV2"]
        by_number = auth_client.get(url(), {"q": "INV1"}).context["invoices"]
        assert [i.invoice_number for i in by_number] == ["INV1"]

    def test_pagination(self, auth_client, customer, design, stone, user):
        for i in range(45):
            make_invoice(customer, design, stone, user, number=f"INV{i + 1}", total=10)
        resp = auth_client.get(url())
        assert (
            len(resp.context["invoices"]) == 20
            and resp.context["page_obj"].paginator.num_pages == 3
        )
        assert len(auth_client.get(url(), {"page": 3}).context["invoices"]) == 5

    def test_bad_page_is_clamped(self, auth_client, invoice):
        assert auth_client.get(url(), {"page": "999"}).status_code == 200
        assert auth_client.get(url(), {"page": "abc"}).status_code == 200

    def test_search_term_is_urlencoded_in_pagination_links(
        self, auth_client, customer, design, stone, user
    ):
        c = Customer.objects.create(name="a&b", phone="1")
        for i in range(25):
            make_invoice(c, design, stone, user, number=f"INV{i + 1}", total=10)
        body = auth_client.get(url(), {"q": "a&b"}).content.decode()
        assert "q=a%26b" in body

    def test_query_count_bounded(
        self, auth_client, customer, design, stone, user, django_assert_max_num_queries
    ):
        for i in range(20):
            make_invoice(customer, design, stone, user, number=f"INV{i + 1}", total=10)
        with django_assert_max_num_queries(12):
            auth_client.get(url())
