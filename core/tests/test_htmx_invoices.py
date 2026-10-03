import pytest
from django.urls import reverse

from core.models import Customer, CustomerPayment, Invoice

from .conftest import make_invoice

HX = {"HTTP_HX_REQUEST": "true"}


def payload(cust, design, stone, user, **over):
    data = {
        "add_invoice": "1", "date": "1404/07/11", "issuer": user.id, "customer": cust.id if cust else "",
        "design": design.id, "stone": stone.id, "design_price_per_piece": "1,000",
        "quantity": "2", "discount": "0", "amount_paid": "0", "payment_type": "cash",
    }  # fmt: skip
    data.update(over)
    return data


@pytest.mark.django_db
class TestInvoiceDrawerForms:
    def test_new_form_partial(self, auth_client, design, stone, user):
        resp = auth_client.get(reverse("invoice_new"), **HX)
        assert resp.status_code == 200
        body = resp.content.decode()
        assert "<html" not in body and 'name="add_invoice"' in body
        assert resp.context["next_number"] == "INV1"
        assert str(design.title) in body and str(stone.name) in body

    def test_new_without_htmx_redirects_to_list_with_flag(self, auth_client):
        resp = auth_client.get(reverse("invoice_new"))
        assert resp.status_code == 302 and resp.url.endswith("?new=1")

    def test_list_flag_marks_auto_open(self, auth_client):
        resp = auth_client.get(reverse("invoices"), {"new": "1"})
        assert "data-auto-open" in resp.content.decode()

    def test_edit_form_prefilled(self, auth_client, invoice):
        resp = auth_client.get(reverse("invoice_edit", args=[invoice.id]), **HX)
        body = resp.content.decode()
        assert 'name="edit_invoice"' in body and f'value="{invoice.id}"' in body
        assert resp.context["values"]["customer"] == invoice.customer_id
        assert resp.context["values"]["design_price_per_piece"] == "۱٬۰۰۰"

    def test_edit_unknown_is_404(self, auth_client):
        assert auth_client.get(reverse("invoice_edit", args=[999]), **HX).status_code == 404

    def test_form_routes_require_login(self, client, invoice):
        assert client.get(reverse("invoice_new"), **HX).status_code == 302
        assert client.get(reverse("invoice_edit", args=[invoice.id]), **HX).status_code == 302


@pytest.mark.django_db
class TestHtmxSubmit:
    def test_success_returns_hx_redirect(self, auth_client, customer, design, stone, user):
        resp = auth_client.post(reverse("invoices"), payload(customer, design, stone, user), **HX)
        assert resp.status_code == 204
        assert resp["HX-Redirect"] == reverse("invoices")
        assert Invoice.objects.count() == 1

    def test_save_and_next_reopens_drawer(self, auth_client, customer, design, stone, user):
        data = payload(customer, design, stone, user, save_next="1")
        resp = auth_client.post(reverse("invoices"), data, **HX)
        assert resp["HX-Redirect"].endswith("?new=1")

    def test_validation_error_rerenders_form_with_422_and_values(
        self, auth_client, customer, design, stone, user
    ):
        data = payload(customer, design, stone, user, amount_paid="999,999,999", note="کلید")
        resp = auth_client.post(reverse("invoices"), data, **HX)
        assert resp.status_code == 422
        body = resp.content.decode()
        assert "بیشتر از جمع فاکتور" in body
        assert "کلید" in body  # what the user typed is preserved
        assert Invoice.objects.count() == 0 and CustomerPayment.objects.count() == 0

    def test_field_errors_are_reported(self, auth_client, customer, design, stone, user):
        data = payload(customer, design, stone, user, quantity="0", date="x")
        resp = auth_client.post(reverse("invoices"), data, **HX)
        assert resp.status_code == 422
        errors = resp.context["errors"]["fields"]
        assert "quantity" in errors and "date" in errors
        assert resp.context["errors"]["summary"]

    def test_edit_error_keeps_edit_mode(self, auth_client, invoice):
        data = {
            "edit_invoice": "1", "invoice_id": invoice.id, "date": "1404/07/12",
            "customer": invoice.customer_id, "design": invoice.design_id, "stone": invoice.stone_id,
            "design_price_per_piece": "1000", "quantity": "1", "discount": "0",
            "amount_paid": "5000", "payment_type": "cash",
        }  # fmt: skip
        resp = auth_client.post(reverse("invoices"), data, **HX)
        assert resp.status_code == 422 and resp.context["editing"] is True

    def test_new_customer_flow_via_htmx(self, auth_client, design, stone, user):
        data = payload(None, design, stone, user, new_customer_name="تازه‌وارد")
        resp = auth_client.post(reverse("invoices"), data, **HX)
        assert resp.status_code == 204
        assert Customer.objects.filter(name="تازه‌وارد").exists()


@pytest.mark.django_db
class TestListFilters:
    def test_results_partial_for_htmx_target(self, auth_client, invoice):
        resp = auth_client.get(reverse("invoices"), **HX, HTTP_HX_TARGET="invoice-results")
        assert "<html" not in resp.content.decode() and "INV1" in resp.content.decode()

    def test_status_filters_and_counts(self, auth_client, customer, design, stone, user):
        make_invoice(customer, design, stone, user, number="INV1", total=100, paid=0)
        make_invoice(customer, design, stone, user, number="INV2", total=100, paid=100)
        make_invoice(
            customer, design, stone, user, number="INV3", total=100, paid=0, payment_type="check"
        )
        ctx = auth_client.get(reverse("invoices")).context
        assert {k: c for k, _, c in ctx["status_filters"]} == {
            "all": 3,
            "owing": 2,
            "check": 1,
            "paid": 1,
        }

        def nums(status):
            response = auth_client.get(reverse("invoices"), {"status": status})
            return sorted(i.invoice_number for i in response.context["invoices"])

        assert (
            nums("paid") == ["INV2"]
            and nums("check") == ["INV3"]
            and nums("owing") == ["INV1", "INV3"]
        )

    def test_unknown_status_falls_back_to_all(self, auth_client, invoice):
        assert auth_client.get(reverse("invoices"), {"status": "zzz"}).context["status"] == "all"

    def test_totals_cover_the_whole_filtered_set_not_just_the_page(
        self, auth_client, customer, design, stone, user
    ):
        for i in range(25):
            make_invoice(customer, design, stone, user, number=f"INV{i + 1}", total=10, paid=0)
        ctx = auth_client.get(reverse("invoices")).context
        assert ctx["totals"]["total"] == 250 and ctx["totals"]["remaining"] == 250
        assert len(ctx["invoices"]) == 20 and ctx["result_count"] == 25

    def test_search_includes_design_title(self, auth_client, invoice):
        ctx = auth_client.get(reverse("invoices"), {"q": "طرح الف"}).context
        assert [i.invoice_number for i in ctx["invoices"]] == ["INV1"]

    def test_status_labels(self, auth_client, customer, design, stone, user):
        import jdatetime

        make_invoice(customer, design, stone, user, number="INV1", total=100, paid=0,
                     payment_type="check", check_due_date=jdatetime.date(1300, 1, 1))  # fmt: skip
        invoice = auth_client.get(reverse("invoices")).context["invoices"][0]
        assert invoice.status == "late" and invoice.days_to_due < 0
