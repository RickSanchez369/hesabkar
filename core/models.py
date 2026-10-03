import django_jalali.db.models as jmodels
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Sum


# ----------------------------
# 1. مشتری (Customers)
# ----------------------------
class Customer(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام مشتری")
    phone = models.CharField(max_length=20, verbose_name="شماره تماس")
    address = models.TextField(blank=True, null=True, verbose_name="آدرس")
    # Denormalised caches, kept in sync by core.signals (sum of invoice remaining/paid).
    # Views read live aggregates, so these only matter for the admin and quick lookups.
    total_debt = models.IntegerField(default=0)
    total_paid = models.IntegerField(default=0)

    class Meta:
        verbose_name = "مشتری"
        verbose_name_plural = "مشتری‌ها"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def recalculate_financials(self):
        """Refresh the cached totals from the invoices with a single aggregate query."""
        totals = Invoice.objects.filter(customer=self).aggregate(
            debt=Sum("remaining_debt"), paid=Sum("amount_paid")
        )
        self.total_debt = totals["debt"] or 0
        self.total_paid = totals["paid"] or 0
        Customer.objects.filter(pk=self.pk).update(
            total_debt=self.total_debt, total_paid=self.total_paid
        )


# ----------------------------
# 2. طرح (Designs)
# ----------------------------
class Design(models.Model):
    title = models.CharField(max_length=100, verbose_name="نام طرح")

    class Meta:
        verbose_name = "طرح"
        verbose_name_plural = "طرح‌ها"
        ordering = ["title"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if self.pk and self.invoice_set.exists():
            raise ValidationError("نمی‌توان طرحی که در فاکتور استفاده شده را ویرایش کرد.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.invoice_set.exists():
            raise ValidationError("این طرح در فاکتورهای فروش استفاده شده و قابل حذف نیست.")
        return super().delete(*args, **kwargs)


# ----------------------------
# 3. سنگ (Stones)
# ----------------------------
class Stone(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام سنگ")
    price_per_box_usd = models.DecimalField(
        max_digits=10, decimal_places=2, verbose_name="قیمت هر کارتن (دلار)"
    )
    # Maintained by core.signals as SUM(buy) - SUM(consume); do not edit by hand.
    stock_box = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, verbose_name="موجودی (کارتن)"
    )

    class Meta:
        verbose_name = "سنگ"
        verbose_name_plural = "سنگ‌ها"
        ordering = ["name"]

    def __str__(self):
        return self.name


# ----------------------------
# 4. تراکنش انبار (Inventory Transactions)
# ----------------------------
class InventoryTransaction(models.Model):
    BUY = "buy"
    CONSUME = "consume"
    TRANSACTION_TYPE = (
        (BUY, "خرید"),
        (CONSUME, "مصرف"),
    )

    stone = models.ForeignKey(Stone, on_delete=models.CASCADE, verbose_name="نوع سنگ")
    date = jmodels.jDateField(verbose_name="تاریخ تراکنش")
    quantity_box = models.DecimalField(
        max_digits=10, decimal_places=2, verbose_name="مقدار (کارتن)"
    )
    type = models.CharField(max_length=10, choices=TRANSACTION_TYPE, verbose_name="نوع تراکنش")

    class Meta:
        verbose_name = "تراکنش انبار"
        verbose_name_plural = "تراکنش‌های انبار"
        ordering = ["-date"]
        indexes = [models.Index(fields=["date", "type"], name="invtx_date_type_idx")]

    def __str__(self):
        return f"{self.get_type_display()} - {self.stone.name} - {self.quantity_box}box"

    # The stock update happens in a post_save/post_delete signal; wrapping the row write and the
    # signal in one transaction guarantees they succeed or fail together.
    def save(self, *args, **kwargs):
        with transaction.atomic():
            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        with transaction.atomic():
            return super().delete(*args, **kwargs)


# ----------------------------
# 5. فاکتور فروش (Invoices)
# ----------------------------
class Invoice(models.Model):
    CASH = "cash"
    CHECK = "check"
    PAYMENT_TYPE = (
        (CASH, "نقدی"),
        (CHECK, "چک"),
    )

    date = jmodels.jDateField(verbose_name="تاریخ فاکتور")
    invoice_number = models.CharField(max_length=20, unique=True, verbose_name="شماره فاکتور")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, verbose_name="مشتری")
    design = models.ForeignKey(Design, on_delete=models.PROTECT, verbose_name="طرح")
    stone = models.ForeignKey(Stone, on_delete=models.PROTECT, verbose_name="نوع سنگ")

    design_price_per_piece = models.PositiveIntegerField(verbose_name="قیمت هر قواره")
    quantity = models.DecimalField(max_digits=6, decimal_places=2, verbose_name="تعداد قواره")
    discount = models.PositiveIntegerField(default=0, verbose_name="تخفیف")
    total_price = models.PositiveIntegerField(verbose_name="جمع کل (محاسبه‌شده)")

    issuer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="صادرکننده"
    )
    payment_type = models.CharField(max_length=10, choices=PAYMENT_TYPE, verbose_name="نوع پرداخت")
    check_due_date = jmodels.jDateField(
        blank=True, null=True, verbose_name="تاریخ چک (در صورت وجود)"
    )
    note = models.CharField(max_length=100, blank=True, null=True, verbose_name="توضیح چک")

    amount_paid = models.PositiveIntegerField(verbose_name="مبلغ پرداخت‌شده")
    remaining_debt = models.PositiveIntegerField(verbose_name="بدهی باقی‌مانده")

    class Meta:
        verbose_name = "فاکتور فروش"
        verbose_name_plural = "فاکتورهای فروش"
        ordering = ["-date"]
        indexes = [models.Index(fields=["date"], name="invoice_date_idx")]

    def __str__(self):
        return f"فاکتور {self.invoice_number}"

    def save(self, *args, **kwargs):
        # amount_paid is the source of truth; remaining_debt is always derived from it.
        if self.amount_paid is None:
            self.amount_paid = 0
        if self.amount_paid > self.total_price:
            raise ValidationError("مبلغ پرداخت‌شده بیشتر از جمع فاکتور است.")
        self.remaining_debt = self.total_price - self.amount_paid
        super().save(*args, **kwargs)


# ----------------------------
# 6. هزینه‌ها (Expenses)
# ----------------------------
class Expense(models.Model):
    date = jmodels.jDateField(verbose_name="تاریخ هزینه")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="ثبت‌کننده"
    )
    amount = models.PositiveIntegerField(verbose_name="مبلغ (تومان)")
    note = models.TextField(blank=True, null=True, verbose_name="توضیح اضافی")

    class Meta:
        verbose_name = "هزینه"
        verbose_name_plural = "هزینه‌ها"
        ordering = ["-date"]
        indexes = [models.Index(fields=["date"], name="expense_date_idx")]

    def __str__(self):
        return f"{self.user} - {self.amount} تومان"

    def save(self, *args, **kwargs):
        if self.amount is None or self.amount <= 0:
            raise ValidationError("مبلغ هزینه باید بیشتر از صفر باشد.")
        super().save(*args, **kwargs)


# ----------------------------
# 7. گزارش مالی (Financial Reports)
# ----------------------------
class FinancialReport(models.Model):
    start_date = jmodels.jDateField(verbose_name="از تاریخ")
    end_date = jmodels.jDateField(verbose_name="تا تاریخ")
    usd_rate = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="نرخ دلار")

    total_pieces_sold = models.PositiveIntegerField(verbose_name="تعداد قواره‌ها")
    total_sales_amount = models.PositiveIntegerField(verbose_name="جمع فروش")
    total_stone_cost = models.PositiveIntegerField(verbose_name="هزینه سنگ‌ها")
    total_expenses = models.PositiveIntegerField(verbose_name="جمع هزینه‌ها")
    net_profit = models.IntegerField(verbose_name="سود خالص")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="ایجادکننده"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")
    is_locked = models.BooleanField(default=False)

    class Meta:
        verbose_name = "گزارش مالی"
        verbose_name_plural = "گزارش‌های مالی"
        ordering = ["-created_at"]

    def __str__(self):
        return f"گزارش {self.start_date} تا {self.end_date}"

    def save(self, *args, **kwargs):
        if self.pk and self.is_locked:
            raise ValidationError("این گزارش قفل شده و قابل تغییر نیست.")
        super().save(*args, **kwargs)


# ----------------------------
# 8. پرداخت مشتری (Customer Payments) — the receipts journal
# ----------------------------
class CustomerPayment(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, verbose_name="مشتری")
    invoice = models.ForeignKey(
        Invoice, null=True, blank=True, on_delete=models.CASCADE, verbose_name="فاکتور مرتبط"
    )
    amount = models.PositiveIntegerField(verbose_name="مبلغ پرداختی")
    date = jmodels.jDateField(verbose_name="تاریخ پرداخت")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ثبت")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name="ثبت‌کننده",
        related_name="payments_registered",
    )
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name="دریافت‌کننده",
        related_name="payments_received",
    )

    class Meta:
        verbose_name = "پرداخت مشتری"
        verbose_name_plural = "پرداخت‌های مشتریان"
        ordering = ["-date"]
        indexes = [models.Index(fields=["date"], name="payment_date_idx")]

    def __str__(self):
        return f"{self.customer.name} - {self.amount} تومان"
