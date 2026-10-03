from django.contrib import admin

from .models import (
    Customer,
    CustomerPayment,
    Design,
    Expense,
    FinancialReport,
    InventoryTransaction,
    Invoice,
    Stone,
)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["name", "phone", "total_debt", "total_paid"]
    search_fields = ["name", "phone"]
    ordering = ["name"]
    readonly_fields = ["total_debt", "total_paid"]  # derived from invoices


@admin.register(Design)
class DesignAdmin(admin.ModelAdmin):
    list_display = ["title"]
    search_fields = ["title"]
    ordering = ["title"]


@admin.register(Stone)
class StoneAdmin(admin.ModelAdmin):
    list_display = ["name", "price_per_box_usd", "stock_box"]
    search_fields = ["name"]
    ordering = ["name"]
    readonly_fields = ["stock_box"]  # derived from inventory transactions


@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):
    list_display = ["stone", "date", "quantity_box", "type"]
    list_filter = ["type", "stone"]
    list_select_related = ["stone"]
    search_fields = ["stone__name"]
    ordering = ["-date"]


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = [
        "invoice_number",
        "customer",
        "date",
        "total_price",
        "amount_paid",
        "remaining_debt",
    ]
    list_filter = ["payment_type", "date"]
    list_select_related = ["customer"]
    search_fields = ["invoice_number", "customer__name"]
    ordering = ["-date"]
    readonly_fields = ["remaining_debt"]  # always total_price - amount_paid


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ["date", "user", "amount", "note"]
    list_filter = ["date"]
    list_select_related = ["user"]
    search_fields = ["user__username"]
    ordering = ["-date"]


@admin.register(FinancialReport)
class FinancialReportAdmin(admin.ModelAdmin):
    """Reports are generated from the Financial page; the admin only lists/deletes them."""

    list_display = [
        "start_date",
        "end_date",
        "total_sales_amount",
        "total_expenses",
        "net_profit",
        "created_by",
    ]
    list_filter = ["created_at"]
    list_select_related = ["created_by"]
    search_fields = ["created_by__username"]
    ordering = ["-created_at"]

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]


@admin.register(CustomerPayment)
class CustomerPaymentAdmin(admin.ModelAdmin):
    list_display = ("customer", "amount", "date", "received_by", "user", "invoice")
    list_filter = ("date", "received_by")
    list_select_related = ("customer", "received_by", "user", "invoice")
    search_fields = ("customer__name", "user__username", "received_by__username")
