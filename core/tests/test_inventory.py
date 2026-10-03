from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.extra.django import TestCase as HypothesisTestCase

from core.models import Design, InventoryTransaction, Stone

from .conftest import buy, consume, jdate, make_invoice
from .helpers import errors, has_msg


def url():
    return reverse("inventory")


@pytest.mark.django_db
class TestStoneAndDesign:
    def test_add_stone(self, auth_client):
        resp = auth_client.post(
            url(), {"add_stone": "1", "name": "سنگ قرمز", "price_per_box_usd": "12.50"}
        )
        assert resp.status_code == 302 and has_msg(resp, "success")
        s = Stone.objects.get(name="سنگ قرمز")
        assert s.price_per_box_usd == Decimal("12.50") and s.stock_box == 0

    @pytest.mark.parametrize("price", ["", "abc", "-1", "1e5"])
    def test_add_stone_invalid_price(self, auth_client, price):
        resp = auth_client.post(url(), {"add_stone": "1", "name": "x", "price_per_box_usd": price})
        assert errors(resp) and Stone.objects.count() == 0

    def test_add_stone_requires_name(self, auth_client):
        resp = auth_client.post(url(), {"add_stone": "1", "name": " ", "price_per_box_usd": "1"})
        assert errors(resp) and Stone.objects.count() == 0

    def test_edit_stone(self, auth_client, stone):
        resp = auth_client.post(
            url(), {"edit_stone": stone.id, "name": "جدید", "price_per_box_usd": "99.5"}
        )
        assert has_msg(resp, "success")
        stone.refresh_from_db()
        assert (stone.name, stone.price_per_box_usd) == ("جدید", Decimal("99.50"))

    def test_edit_stone_unknown(self, auth_client):
        resp = auth_client.post(url(), {"edit_stone": "999", "name": "x", "price_per_box_usd": "1"})
        assert has_msg(resp, "error", "یافت نشد")

    def test_edit_stone_invalid_price_keeps_old(self, auth_client, stone):
        resp = auth_client.post(
            url(), {"edit_stone": stone.id, "name": "x", "price_per_box_usd": "zzz"}
        )
        assert errors(resp)
        stone.refresh_from_db()
        assert stone.price_per_box_usd == Decimal("10.00")

    def test_add_and_edit_design(self, auth_client, design):
        auth_client.post(url(), {"add_design": "1", "title": "طرح ب"})
        assert Design.objects.filter(title="طرح ب").exists()
        resp = auth_client.post(url(), {"edit_design": design.id, "title": "طرح الف ۲"})
        assert has_msg(resp, "success")
        design.refresh_from_db()
        assert design.title == "طرح الف ۲"

    def test_add_design_requires_title(self, auth_client):
        resp = auth_client.post(url(), {"add_design": "1", "title": ""})
        assert errors(resp) and Design.objects.count() == 0

    def test_edit_used_design_is_a_message_not_a_500(
        self, auth_client, design, customer, stone, user
    ):
        make_invoice(customer, design, stone, user)
        resp = auth_client.post(url(), {"edit_design": design.id, "title": "عوض"})
        assert resp.status_code == 302 and errors(resp)
        design.refresh_from_db()
        assert design.title == "طرح الف"

    def test_edit_unknown_design(self, auth_client):
        resp = auth_client.post(url(), {"edit_design": "999", "title": "x"})
        assert has_msg(resp, "error", "یافت نشد")


@pytest.mark.django_db
class TestTransactions:
    def add(self, client, stone, qty="5", typ="buy", date="1404/07/11"):
        return client.post(
            url(),
            {
                "add_transaction": "1",
                "stone": stone.id,
                "quantity_box": qty,
                "type": typ,
                "date": date,
            },
        )

    def test_buy_increases_and_consume_decreases_stock(self, auth_client, stone, stock):
        assert has_msg(self.add(auth_client, stone, "5", "buy"), "success")
        assert stock() == Decimal("5.00")
        self.add(auth_client, stone, "1.5", "consume")
        assert stock() == Decimal("3.50")

    def test_persian_digits_and_slash_date(self, auth_client, stone, stock):
        self.add(auth_client, stone, "۲٫۵", "buy", "۱۴۰۴/۰۷/۱۱")
        assert stock() == Decimal("2.50")
        assert str(InventoryTransaction.objects.get().date) == str(jdate(1404, 7, 11))

    @pytest.mark.parametrize(
        "over",
        [
            {"qty": "0"},
            {"qty": "-1"},
            {"qty": "abc"},
            {"qty": ""},
            {"typ": "steal"},
            {"typ": ""},
            {"date": "bad"},
            {"date": ""},
        ],
    )
    def test_invalid_transaction_rejected(self, auth_client, stone, stock, over):
        resp = self.add(auth_client, stone, **over)
        assert resp.status_code == 302 and errors(resp)
        assert InventoryTransaction.objects.count() == 0 and stock() == 0

    def test_unknown_stone(self, auth_client):
        resp = auth_client.post(
            url(),
            {
                "add_transaction": "1",
                "stone": "999",
                "quantity_box": "1",
                "type": "buy",
                "date": "1404/07/11",
            },
        )
        assert errors(resp) and InventoryTransaction.objects.count() == 0

    def test_consume_may_exceed_stock(self, auth_client, stone, stock):
        self.add(auth_client, stone, "3", "consume")
        assert stock() == Decimal("-3.00")

    def edit(self, client, tx, **over):
        data = {
            "edit_transaction": tx.id,
            "stone": tx.stone_id,
            "quantity_box": str(tx.quantity_box),
            "type": tx.type,
            "date": "1404/07/12",
        }
        data.update(over)
        return client.post(url(), data)

    def test_edit_quantity(self, auth_client, stone, stock):
        tx = buy(stone, 5)
        assert stock() == 5
        assert has_msg(self.edit(auth_client, tx, quantity_box="8"), "success")
        assert stock() == 8

    def test_edit_type_flip(self, auth_client, stone, stock):
        tx = buy(stone, 5)
        self.edit(auth_client, tx, type="consume")
        assert stock() == -5

    def test_edit_moves_between_stones(self, auth_client, stone, stock):
        other = Stone.objects.create(name="دیگر", price_per_box_usd=1)
        tx = buy(stone, 5)
        self.edit(auth_client, tx, stone=other.id)
        other.refresh_from_db()
        assert stock() == 0 and other.stock_box == 5

    def test_edit_invalid_leaves_state(self, auth_client, stone, stock):
        tx = buy(stone, 5)
        resp = self.edit(auth_client, tx, quantity_box="abc")
        assert errors(resp) and stock() == 5

    def test_edit_unknown_transaction(self, auth_client):
        resp = auth_client.post(
            url(),
            {
                "edit_transaction": "999",
                "stone": "1",
                "quantity_box": "1",
                "type": "buy",
                "date": "1404/07/11",
            },
        )
        assert has_msg(resp, "error", "یافت نشد")

    def test_listing_context(self, auth_client, stone):
        buy(stone, 1)
        resp = auth_client.get(url())
        assert list(resp.context["stones"]) == [stone]
        assert len(resp.context["transactions"]) == 1


@pytest.mark.django_db
class TestStockSignals:
    def test_delete_reverts_stock(self, stone, stock):
        tx = buy(stone, 5)
        consume(stone, 2)
        tx.delete()
        assert stock() == -2

    def test_delete_consume_reverts_stock(self, stone, stock):
        buy(stone, 5)
        tx = consume(stone, 2)
        assert stock() == 3
        tx.delete()
        assert stock() == 5

    def test_raw_save_from_loaddata_does_not_double_apply(self, stone, stock):
        from django.db.models.signals import post_save

        tx = InventoryTransaction(stone=stone, date=jdate(), quantity_box=Decimal("4"), type="buy")
        post_save.send(InventoryTransaction, instance=tx, created=True, raw=True)
        assert stock() == 0

    def test_stale_instance_does_not_clobber_stock(self, stone, stock):
        """Updating stock must be a DB-side increment, not read-modify-write."""
        stale = Stone.objects.get(pk=stone.pk)
        buy(stone, 5)
        consume(stale, 1)  # `stale.stock_box` is still 0 in memory
        assert stock() == 4

    def test_design_in_use_cannot_be_deleted(self, design, customer, stone, user):
        make_invoice(customer, design, stone, user)
        with pytest.raises((ValidationError, Exception)):
            design.delete()
        assert Design.objects.filter(pk=design.pk).exists()


class TestStockInvariant(HypothesisTestCase):
    """stock == sum(buy) - sum(consume) after any sequence of create/edit/delete."""

    op = st.tuples(
        st.sampled_from(["buy", "consume", "edit", "delete"]),
        st.integers(min_value=1, max_value=50),
        st.integers(min_value=0, max_value=20),
        st.integers(min_value=0, max_value=1),
    )

    @settings(max_examples=60, deadline=None, suppress_health_check=list(HealthCheck))
    @given(st.lists(op, min_size=1, max_size=25))
    def test_invariant(self, ops):
        Stone.objects.all().delete()
        InventoryTransaction.objects.all().delete()
        stones = [Stone.objects.create(name=f"s{i}", price_per_box_usd=1) for i in range(2)]
        for kind, qty, idx, which in ops:
            stone = stones[which]
            txs = list(InventoryTransaction.objects.order_by("id"))
            if kind in ("buy", "consume"):
                InventoryTransaction.objects.create(
                    stone=stone, date=jdate(), quantity_box=Decimal(qty), type=kind
                )
            elif txs and kind == "edit":
                tx = txs[idx % len(txs)]
                tx.quantity_box = Decimal(qty)
                tx.stone = stone
                tx.type = "buy" if qty % 2 else "consume"
                tx.save()
            elif txs and kind == "delete":
                txs[idx % len(txs)].delete()
        for s in stones:
            s.refresh_from_db()
            expected = Decimal(0)
            for t in InventoryTransaction.objects.filter(stone=s):
                expected += t.quantity_box if t.type == "buy" else -t.quantity_box
            assert s.stock_box == expected
