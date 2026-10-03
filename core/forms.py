"""Forms for every POST action. They normalise Persian digits/separators and Jalali dates,
and report problems as Persian messages instead of letting bad input reach the database."""

from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from .models import Customer, Design, InventoryTransaction, Invoice, Stone
from .utils import parse_decimal, parse_jalali_date, parse_money

User = get_user_model()

INVALID_CHOICE = "گزینه‌ی انتخاب‌شده معتبر نیست."


# ----------------------------------------------------------------------------- fields
class MoneyField(forms.Field):
    """Whole-Toman amount. Accepts '۱,۲۰۰' / '1200'; empty -> 0 unless required."""

    def __init__(self, *, minimum=0, **kwargs):
        self.minimum = minimum
        super().__init__(**kwargs)

    def clean(self, value):
        amount = parse_money(value, required=self.required)
        if amount < self.minimum:
            raise ValidationError(f"مبلغ باید حداقل {self.minimum} باشد.")
        return amount


class DecimalInput(forms.Field):
    """Non-negative decimal with Persian digit support; `positive=True` rejects zero."""

    def __init__(self, *, positive=False, default=None, **kwargs):
        self.positive = positive
        self.default = default
        super().__init__(**kwargs)

    def clean(self, value):
        number = parse_decimal(value, required=self.required, default=self.default)
        if number is not None and self.positive and number <= 0:
            raise ValidationError("مقدار باید بیشتر از صفر باشد.")
        return number


class JalaliDateField(forms.Field):
    """Jalali (or Gregorian) date text -> jdatetime.date. Empty allowed only if not required."""

    def clean(self, value):
        if value is None or not str(value).strip():
            if self.required:
                raise ValidationError("تاریخ وارد نشده است.")
            return None
        return parse_jalali_date(value)


def _choice(queryset, label, required=True):
    return forms.ModelChoiceField(
        queryset=queryset,
        label=label,
        required=required,
        error_messages={"invalid_choice": INVALID_CHOICE, "required": f"{label} انتخاب نشده است."},
    )


class BaseForm(forms.Form):
    def error_text(self):
        parts = []
        for name, errs in self.errors.items():
            label = self.fields[name].label if name in self.fields else ""
            for err in errs:
                parts.append(f"{label}: {err}" if label else str(err))
        return "؛ ".join(parts)


# ----------------------------------------------------------------------------- forms
class CustomerForm(BaseForm):
    name = forms.CharField(label="نام مشتری", max_length=100, strip=True)
    phone = forms.CharField(label="شماره تماس", max_length=20, required=False, strip=True)
    address = forms.CharField(label="آدرس", required=False, strip=True)


class PaymentForm(BaseForm):
    received_by = _choice(User.objects.all(), "دریافت‌کننده")
    payment_amount = MoneyField(label="مبلغ پرداختی", required=True, minimum=1)
    date = JalaliDateField(label="تاریخ")


class InvoiceForm(BaseForm):
    date = JalaliDateField(label="تاریخ فاکتور")
    issuer = _choice(User.objects.all(), "صادرکننده", required=False)
    customer = _choice(Customer.objects.all(), "مشتری", required=False)
    new_customer_name = forms.CharField(
        label="نام مشتری جدید", max_length=100, required=False, strip=True
    )
    new_customer_phone = forms.CharField(
        label="تلفن مشتری جدید", max_length=20, required=False, strip=True
    )
    new_customer_address = forms.CharField(label="آدرس مشتری جدید", required=False, strip=True)
    design = _choice(Design.objects.all(), "طرح")
    stone = _choice(Stone.objects.all(), "نوع سنگ")
    design_price_per_piece = MoneyField(label="قیمت هر قواره", required=False)
    quantity = DecimalInput(label="تعداد قواره", required=True, positive=True)
    discount = MoneyField(label="تخفیف", required=False)
    amount_paid = MoneyField(label="مبلغ پرداخت‌شده", required=False)
    payment_type = forms.ChoiceField(
        label="نوع پرداخت",
        choices=Invoice.PAYMENT_TYPE,
        error_messages={
            "invalid_choice": INVALID_CHOICE,
            "required": "نوع پرداخت انتخاب نشده است.",
        },
    )
    check_due_date = JalaliDateField(label="تاریخ چک", required=False)
    note = forms.CharField(label="توضیح", max_length=100, required=False, strip=True)

    def clean(self):
        data = super().clean()
        if (
            data.get("new_customer_name") == ""
            and not data.get("customer")
            and "customer" not in self.errors
        ):
            self.add_error("customer", "لطفاً یک مشتری انتخاب کنید یا مشتری جدید وارد نمایید.")
        return data


class EditInvoiceForm(InvoiceForm):
    """Same as InvoiceForm, but the customer is mandatory (no inline new customer on edit)."""

    customer = _choice(Customer.objects.all(), "مشتری")


class StoneForm(BaseForm):
    name = forms.CharField(label="نام سنگ", max_length=100, strip=True)
    price_per_box_usd = DecimalInput(label="قیمت هر کارتن (دلار)", required=True)

    def clean_price_per_box_usd(self):
        price = self.cleaned_data["price_per_box_usd"]
        if price >= Decimal("10") ** 8:
            raise ValidationError("قیمت بیش از حد بزرگ است.")
        return price.quantize(Decimal("0.01"))


class DesignForm(BaseForm):
    title = forms.CharField(label="نام طرح", max_length=100, strip=True)


class TransactionForm(BaseForm):
    stone = _choice(Stone.objects.all(), "نوع سنگ")
    quantity_box = DecimalInput(label="مقدار (کارتن)", required=True, positive=True)
    type = forms.ChoiceField(
        label="نوع تراکنش",
        choices=InventoryTransaction.TRANSACTION_TYPE,
        error_messages={
            "invalid_choice": INVALID_CHOICE,
            "required": "نوع تراکنش انتخاب نشده است.",
        },
    )
    date = JalaliDateField(label="تاریخ")

    def clean_quantity_box(self):
        quantity = self.cleaned_data["quantity_box"]
        if quantity >= Decimal("10") ** 8:
            raise ValidationError("مقدار بیش از حد بزرگ است.")
        return quantity.quantize(Decimal("0.01"))


class ExpenseForm(BaseForm):
    date = JalaliDateField(label="تاریخ")
    user = _choice(User.objects.all(), "ثبت‌کننده", required=False)
    amount = MoneyField(label="مبلغ", required=True, minimum=1)
    note = forms.CharField(label="توضیح", max_length=200, required=False, strip=True)


class ReportForm(BaseForm):
    start_date = JalaliDateField(label="از تاریخ")
    end_date = JalaliDateField(label="تا تاریخ")
    usd_rate = DecimalInput(label="نرخ دلار", required=True, positive=True)


class DateRangeForm(BaseForm):
    """Optional GET filter; an invalid or empty side is simply ignored."""

    start_date = JalaliDateField(label="از تاریخ", required=False)
    end_date = JalaliDateField(label="تا تاریخ", required=False)

    def range(self):
        """(start, end) as jdatetime.date or None, swapped if given in reverse order."""
        self.is_valid()  # fills cleaned_data with every side that parsed
        start = self.cleaned_data.get("start_date")
        end = self.cleaned_data.get("end_date")
        if start and end and start > end:
            start, end = end, start
        return start, end
