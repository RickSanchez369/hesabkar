"""Keep derived data consistent no matter how rows are written (views, admin, shell).

* Customer.total_debt / total_paid  <- aggregates of that customer's invoices
* Stone.stock_box                   <- SUM(buy) - SUM(consume), applied as DB-side increments

All handlers ignore `raw=True` (fixture loading / restores already contain the derived values).
"""

from django.db.models import F
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import Customer, InventoryTransaction, Invoice, Stone


# ---------------------------------------------------------------- invoices -> customer totals
@receiver(pre_save, sender=Invoice)
def remember_previous_customer(sender, instance, raw=False, **kwargs):
    instance._previous_customer_id = None
    if instance.pk and not raw:
        instance._previous_customer_id = (
            Invoice.objects.filter(pk=instance.pk).values_list("customer_id", flat=True).first()
        )


def _sync_customers(*customer_ids):
    for customer in Customer.objects.filter(pk__in={c for c in customer_ids if c}):
        customer.recalculate_financials()


@receiver(post_save, sender=Invoice)
def sync_customer_after_invoice_save(sender, instance, raw=False, **kwargs):
    if raw:
        return
    _sync_customers(instance.customer_id, getattr(instance, "_previous_customer_id", None))


@receiver(post_delete, sender=Invoice)
def sync_customer_after_invoice_delete(sender, instance, **kwargs):
    _sync_customers(instance.customer_id)


# ------------------------------------------------------ inventory transactions -> stone stock
def _delta(tx_type, quantity):
    return quantity if tx_type == InventoryTransaction.BUY else -quantity


def _apply(stone_id, tx_type, quantity, sign):
    """Add (sign=+1) or revert (sign=-1) one transaction's effect on a stone's stock."""
    Stone.objects.filter(pk=stone_id).update(
        stock_box=F("stock_box") + sign * _delta(tx_type, quantity)
    )


@receiver(pre_save, sender=InventoryTransaction)
def remember_previous_transaction(sender, instance, raw=False, **kwargs):
    instance._previous_state = None
    if instance.pk and not raw:
        instance._previous_state = (
            InventoryTransaction.objects.filter(pk=instance.pk)
            .values_list("stone_id", "type", "quantity_box")
            .first()
        )


@receiver(post_save, sender=InventoryTransaction)
def update_stock_after_save(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    previous = getattr(instance, "_previous_state", None)
    if previous:
        old_stone_id, old_type, old_quantity = previous
        _apply(old_stone_id, old_type, old_quantity, -1)
    _apply(instance.stone_id, instance.type, instance.quantity_box, +1)


@receiver(post_delete, sender=InventoryTransaction)
def update_stock_after_delete(sender, instance, **kwargs):
    _apply(instance.stone_id, instance.type, instance.quantity_box, -1)
