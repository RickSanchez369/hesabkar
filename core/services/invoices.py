import re
from decimal import Decimal

from django.db import IntegrityError, transaction

from core.exceptions import BusinessRuleError
from core.models import Customer, CustomerPayment, Invoice
from core.utils import fa_money, to_toman

PREFIX = "INV"
_NUMBER_RE = re.compile(rf"^{PREFIX}(\d+)$")
_NUMBER_RETRIES = 5


def next_invoice_number():
    """INV<n+1> where n is the highest numeric suffix in use (ignores foreign/legacy formats)."""
    highest = 0
    numbers = Invoice.objects.filter(invoice_number__startswith=PREFIX).values_list(
        "invoice_number", flat=True
    )
    for number in numbers:
        match = _NUMBER_RE.match(number)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{PREFIX}{highest + 1}"


def compute_amounts(price, quantity, discount, paid):
    """-> (total_price, remaining_debt) in whole Toman; raises BusinessRuleError on bad combos."""
    gross = to_toman(Decimal(price) * Decimal(quantity))
    if discount > gross:
        raise BusinessRuleError(
            f"تخفیف ({fa_money(discount)}) بیشتر از جمع فاکتور ({fa_money(gross)} تومان) است."
        )
    total = gross - discount
    if paid > total:
        raise BusinessRuleError(
            f"مبلغ پرداخت‌شده ({fa_money(paid)}) بیشتر از جمع فاکتور ({fa_money(total)} تومان) است."
        )
    return total, total - paid


def _fields(cleaned):
    return {
        "date": cleaned["date"],
        "design": cleaned["design"],
        "stone": cleaned["stone"],
        "design_price_per_piece": cleaned["design_price_per_piece"],
        "quantity": cleaned["quantity"],
        "discount": cleaned["discount"],
        "payment_type": cleaned["payment_type"],
        "check_due_date": cleaned["check_due_date"],
        "note": cleaned["note"] or "",
        "amount_paid": cleaned["amount_paid"],
    }


@transaction.atomic
def create_invoice(cleaned, recorded_by):
    """Create an invoice (and a linked receipt when something was paid up-front).

    Everything is validated before any row is written, and the whole operation is atomic,
    so a failure never leaves an orphan customer or a half-created invoice.
    """
    fields = _fields(cleaned)
    total, remaining = compute_amounts(
        fields["design_price_per_piece"],
        fields["quantity"],
        fields["discount"],
        fields["amount_paid"],
    )
    issuer = cleaned.get("issuer") or recorded_by

    customer = cleaned.get("customer")
    new_name = cleaned.get("new_customer_name")
    if new_name:
        customer = Customer.objects.create(
            name=new_name,
            phone=cleaned.get("new_customer_phone") or "",
            address=cleaned.get("new_customer_address") or "",
        )

    invoice = None
    for attempt in range(_NUMBER_RETRIES):
        try:
            with transaction.atomic():
                invoice = Invoice.objects.create(
                    invoice_number=next_invoice_number(),
                    customer=customer,
                    issuer=issuer,
                    total_price=total,
                    remaining_debt=remaining,
                    **fields,
                )
            break
        except IntegrityError:
            # Another request took the same number between our read and write: try the next one.
            if attempt == _NUMBER_RETRIES - 1:
                raise

    if invoice.amount_paid > 0:
        CustomerPayment.objects.create(
            customer=customer,
            invoice=invoice,
            amount=invoice.amount_paid,
            date=invoice.date,
            user=recorded_by,
            received_by=issuer,
        )
    return invoice


@transaction.atomic
def update_invoice(invoice, cleaned):
    fields = _fields(cleaned)
    total, remaining = compute_amounts(
        fields["design_price_per_piece"],
        fields["quantity"],
        fields["discount"],
        fields["amount_paid"],
    )
    for name, value in fields.items():
        setattr(invoice, name, value)
    invoice.customer = cleaned["customer"]
    invoice.issuer = cleaned.get("issuer") or invoice.issuer
    invoice.total_price = total
    invoice.remaining_debt = remaining
    invoice.save()
    return invoice
