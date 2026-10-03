"""Shared fixtures. All data is fake; nothing here touches a real database."""

from decimal import Decimal

import jdatetime
import pytest
from django.contrib.auth.models import User
from django.core.cache import cache

from core.models import (
    Customer,
    CustomerPayment,
    Design,
    InventoryTransaction,
    Invoice,
    Stone,
)

PASSWORD = "pass-12345"


@pytest.fixture(autouse=True)
def _clear_cache():
    """Login throttling lives in the cache; never let it leak between tests."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user(db):
    return User.objects.create_user("ali", password=PASSWORD)


@pytest.fixture
def other_user(db):
    return User.objects.create_user("sara", password=PASSWORD)


@pytest.fixture
def auth_client(client, user):
    client.force_login(user)
    return client


@pytest.fixture
def customer(db):
    return Customer.objects.create(name="مشتری نمونه", phone="09120000000", address="تهران")


@pytest.fixture
def design(db):
    return Design.objects.create(title="طرح الف")


@pytest.fixture
def stone(db):
    return Stone.objects.create(name="سنگ سفید", price_per_box_usd=Decimal("10.00"))


def jdate(y=1404, m=7, d=11):
    return jdatetime.date(y, m, d)


def make_invoice(
    customer,
    design,
    stone,
    user,
    *,
    number="INV1",
    total=1000,
    paid=0,
    quantity="1",
    date=None,
    payment_type="cash",
    **extra,
):
    """Create an invoice the way the app stores one (total/paid/remaining consistent)."""
    return Invoice.objects.create(
        date=date or jdate(),
        invoice_number=number,
        customer=customer,
        design=design,
        stone=stone,
        design_price_per_piece=total,
        quantity=Decimal(quantity),
        discount=0,
        total_price=total,
        issuer=user,
        payment_type=payment_type,
        amount_paid=paid,
        remaining_debt=total - paid,
        **extra,
    )


@pytest.fixture
def invoice(customer, design, stone, user):
    return make_invoice(customer, design, stone, user, total=1000, paid=0)


@pytest.fixture
def stock(stone):
    """Return a helper that reads fresh stock from the DB."""

    def _stock():
        stone.refresh_from_db()
        return stone.stock_box

    return _stock


def buy(stone, qty, date=None):
    return InventoryTransaction.objects.create(
        stone=stone, date=date or jdate(), quantity_box=Decimal(str(qty)), type="buy"
    )


def consume(stone, qty, date=None):
    return InventoryTransaction.objects.create(
        stone=stone, date=date or jdate(), quantity_box=Decimal(str(qty)), type="consume"
    )


def pay(customer, amount, user, invoice=None, date=None, received_by=None):
    return CustomerPayment.objects.create(
        customer=customer,
        invoice=invoice,
        amount=amount,
        date=date or jdate(),
        user=user,
        received_by=received_by or user,
    )
