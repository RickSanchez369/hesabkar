from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
from django.db.models import Sum
from threading import local
from decimal import Decimal

from .models import (
    Invoice,
    CustomerPayment,
    InventoryTransaction,
    Stone
)

# حافظه موقتی برای ذخیره داده‌های قبل از ویرایش تراکنش انبار
_thread_locals = local()

# ----------------------------
# 📌 سیگنال‌های مرتبط با فاکتور فروش
# ----------------------------

@receiver(post_save, sender=Invoice)
@receiver(post_delete, sender=Invoice)
def update_customer_financials_after_invoice_change(sender, instance, **kwargs):
    if instance.customer:
        instance.customer.recalculate_financials()


# ----------------------------
# 📌 سیگنال‌های مرتبط با پرداخت مشتری
# ----------------------------

@receiver(post_save, sender=CustomerPayment)
def update_invoice_and_customer_after_payment_save(sender, instance, created, **kwargs):
    if instance.invoice:
        invoice = instance.invoice
        total_paid = CustomerPayment.objects.filter(invoice=invoice).aggregate(
            total=Sum('amount'))['total'] or 0
        invoice.remaining_debt = invoice.total_price - total_paid
        invoice.save()

        if invoice.customer:
            invoice.customer.recalculate_financials()

@receiver(post_delete, sender=CustomerPayment)
def update_invoice_and_customer_after_payment_delete(sender, instance, **kwargs):
    if instance.invoice:
        invoice = instance.invoice
        total_paid = CustomerPayment.objects.filter(invoice=invoice).aggregate(
            total=Sum('amount'))['total'] or 0
        invoice.remaining_debt = invoice.total_price - total_paid
        invoice.save()

        if invoice.customer:
            invoice.customer.recalculate_financials()

# ----------------------------
# 📌 سیگنال‌های مرتبط با تراکنش انبار
# ----------------------------

@receiver(pre_save, sender=InventoryTransaction)
def cache_old_transaction_before_update(sender, instance, **kwargs):
    """
    پیش از ذخیره، اطلاعات قبلی تراکنش را ذخیره کن
    """
    if instance.pk:
        try:
            old_instance = InventoryTransaction.objects.get(pk=instance.pk)
            _thread_locals.old_transaction = {
                'stone_id': old_instance.stone_id,
                'quantity_box': old_instance.quantity_box,
                'type': old_instance.type
            }
        except InventoryTransaction.DoesNotExist:
            _thread_locals.old_transaction = None
    else:
        _thread_locals.old_transaction = None


@receiver(post_save, sender=InventoryTransaction)
def update_stone_stock_after_transaction_save(sender, instance, created, **kwargs):
    """
    پس از ذخیره تراکنش، موجودی سنگ را اصلاح کن (در هر دو حالت ایجاد و ویرایش)
    """
    if created:
        # حالت ایجاد
        if instance.type == 'buy':
            instance.stone.stock_box += instance.quantity_box
        elif instance.type == 'consume':
            instance.stone.stock_box -= instance.quantity_box
        instance.stone.save()
    else:
        old = getattr(_thread_locals, 'old_transaction', None)
        if old:
            # حذف اثر تراکنش قبلی
            if old['stone_id'] == instance.stone.id:
                if old['type'] == 'buy':
                    instance.stone.stock_box -= old['quantity_box']
                elif old['type'] == 'consume':
                    instance.stone.stock_box += old['quantity_box']
            else:
                prev_stone = Stone.objects.get(pk=old['stone_id'])
                if old['type'] == 'buy':
                    prev_stone.stock_box -= old['quantity_box']
                elif old['type'] == 'consume':
                    prev_stone.stock_box += old['quantity_box']
                prev_stone.save()

        # اعمال تراکنش جدید
        if instance.type == 'buy':
            instance.stone.stock_box += instance.quantity_box
        elif instance.type == 'consume':
            instance.stone.stock_box -= instance.quantity_box
        instance.stone.save()


@receiver(post_delete, sender=InventoryTransaction)
def update_stone_stock_after_transaction_delete(sender, instance, **kwargs):
    """
    پس از حذف تراکنش، موجودی سنگ را اصلاح کن
    """
    if instance.type == 'buy':
        instance.stone.stock_box -= instance.quantity_box
    elif instance.type == 'consume':
        instance.stone.stock_box += instance.quantity_box
    instance.stone.save()
