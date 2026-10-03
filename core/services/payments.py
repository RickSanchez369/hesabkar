from django.db import transaction

from core.exceptions import BusinessRuleError
from core.models import CustomerPayment, Invoice
from core.utils import fa_money


@transaction.atomic
def receive_customer_payment(*, customer, receiver, amount, date, recorded_by):
    """Spread a payment over the customer's unpaid invoices, oldest first.

    Each touched invoice gets its own receipt row linked to it, so reports can trace every
    Toman. All-or-nothing: any failure rolls back every invoice and receipt.
    """
    unpaid = list(
        Invoice.objects.filter(customer=customer, remaining_debt__gt=0).order_by("date", "id")
    )
    debt = sum(invoice.remaining_debt for invoice in unpaid)
    if debt == 0:
        raise BusinessRuleError("این مشتری بدهی ندارد.")
    if amount > debt:
        raise BusinessRuleError(f"مبلغ وارد شده بیشتر از بدهی مشتری ({fa_money(debt)} تومان) است.")

    remaining = amount
    receipts = []
    for invoice in unpaid:
        if remaining <= 0:
            break
        part = min(remaining, invoice.remaining_debt)
        invoice.amount_paid += part
        invoice.save()
        receipts.append(
            CustomerPayment.objects.create(
                customer=customer,
                invoice=invoice,
                amount=part,
                date=date,
                user=recorded_by,
                received_by=receiver,
            )
        )
        remaining -= part
    return receipts
