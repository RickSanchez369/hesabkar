from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.models.deletion import ProtectedError

from core.models import Customer, Design, Expense, Stone

from .conftest import jdate, make_invoice, pay


@pytest.mark.django_db
class TestCustomerTotals:
    def test_totals_follow_invoices(self, customer, design, stone, user):
        a = make_invoice(customer, design, stone, user, number="INV1", total=1000, paid=300)
        make_invoice(customer, design, stone, user, number="INV2", total=500, paid=0)
        customer.refresh_from_db()
        assert (customer.total_debt, customer.total_paid) == (1200, 300)
        a.delete()
        customer.refresh_from_db()
        assert (customer.total_debt, customer.total_paid) == (500, 0)

    def test_invoice_edit_via_orm_keeps_remaining_consistent(self, invoice):
        invoice.amount_paid = 400
        invoice.save()
        assert invoice.remaining_debt == 600

    def test_changing_customer_updates_old_and_new(self, invoice, customer):
        other = Customer.objects.create(name="o", phone="1")
        invoice.customer = other
        invoice.save()
        customer.refresh_from_db()
        other.refresh_from_db()
        assert (customer.total_debt, other.total_debt) == (0, 1000)

    def test_payment_rows_alone_do_not_change_invoice(self, invoice, customer, user):
        """amount_paid on the invoice is the source of truth; the payment row is the receipt journal."""
        pay(customer, 300, user, invoice=invoice)
        invoice.refresh_from_db()
        assert (invoice.amount_paid, invoice.remaining_debt) == (0, 1000)


@pytest.mark.django_db
class TestModelRules:
    def test_invoice_requires_unique_number(self, customer, design, stone, user):
        make_invoice(customer, design, stone, user, number="INV1")
        from django.db import IntegrityError, transaction

        with pytest.raises(IntegrityError), transaction.atomic():
            make_invoice(customer, design, stone, user, number="INV1")

    def test_used_design_cannot_be_renamed(self, design, invoice):
        design.title = "x"
        with pytest.raises(ValidationError):
            design.save()

    def test_unused_design_can_be_renamed_and_deleted(self, design):
        design.title = "x"
        design.save()
        design.delete()
        assert not Design.objects.exists()

    def test_deleting_used_stone_is_blocked(self, invoice, stone):
        with pytest.raises(ProtectedError):
            stone.delete()

    def test_deleting_customer_with_invoices_is_blocked(self, invoice, customer):
        with pytest.raises(ProtectedError):
            customer.delete()

    def test_deleting_design_with_invoices_is_blocked(self, invoice, design):
        with pytest.raises((ProtectedError, ValidationError)):
            design.delete()

    def test_deleting_user_keeps_invoices(self, invoice, user):
        user.delete()
        invoice.refresh_from_db()
        assert invoice.issuer is None

    def test_expense_amount_must_be_positive(self, user):
        with pytest.raises(ValidationError):
            Expense.objects.create(date=jdate(), user=user, amount=0)

    def test_stone_defaults(self):
        s = Stone.objects.create(name="s", price_per_box_usd=Decimal("1.00"))
        assert s.stock_box == 0

    def test_string_representations(self, invoice, customer, design, stone):
        assert (
            str(customer) == "مشتری نمونه" and str(design) == "طرح الف" and "INV1" in str(invoice)
        )


@pytest.mark.django_db
class TestAdminSmoke:
    @pytest.mark.parametrize(
        "model",
        [
            "customer",
            "design",
            "stone",
            "inventorytransaction",
            "invoice",
            "expense",
            "financialreport",
            "customerpayment",
        ],
    )
    def test_changelist_renders(self, client, django_user_model, model, invoice):
        admin = django_user_model.objects.create_superuser("root", "r@example.com", "pw")
        client.force_login(admin)
        assert client.get(f"/admin/core/{model}/").status_code == 200

    def test_derived_fields_are_read_only_in_admin(self, client, django_user_model, invoice, stone):
        admin = django_user_model.objects.create_superuser("root", "r@example.com", "pw")
        client.force_login(admin)
        html = client.get(f"/admin/core/stone/{stone.pk}/change/").content.decode()
        assert 'name="stock_box"' not in html


@pytest.mark.django_db(transaction=True)
class TestMigrations:
    def test_no_pending_model_changes(self):
        call_command("makemigrations", "--check", "--dry-run")

    def test_data_migration_backfills_customer_totals(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("core", "0002_customer_total_debt_customer_total_paid_and_more")])
        old_apps = executor.loader.project_state(
            [("core", "0002_customer_total_debt_customer_total_paid_and_more")]
        ).apps
        OldCustomer = old_apps.get_model("core", "Customer")
        OldInvoice = old_apps.get_model("core", "Invoice")
        OldDesign = old_apps.get_model("core", "Design")
        OldStone = old_apps.get_model("core", "Stone")
        c = OldCustomer.objects.create(name="m", phone="1", total_debt=0, total_paid=0)
        d = OldDesign.objects.create(title="d")
        s = OldStone.objects.create(name="s", price_per_box_usd=1)
        OldInvoice.objects.create(
            date="2025-01-01",
            invoice_number="INV1",
            customer=c,
            design=d,
            stone=s,
            design_price_per_piece=100,
            quantity=1,
            discount=0,
            total_price=100,
            payment_type="cash",
            amount_paid=30,
            remaining_debt=70,
        )
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        c.refresh_from_db() if hasattr(c, "refresh_from_db") else None
        new = Customer.objects.get(pk=c.pk)
        assert (new.total_debt, new.total_paid) == (70, 30)
