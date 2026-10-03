import json

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Sum
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from core.exceptions import BusinessRuleError
from core.forms import CustomerForm, PaymentForm
from core.models import Customer, Invoice
from core.services.payments import receive_customer_payment
from core.templatetags.ui import toman
from core.utils import fa_money

from .common import flash_form_errors, flash_rule_error

User = get_user_model()


def _add_customer(request):
    form = CustomerForm(request.POST)
    if not form.is_valid():
        flash_form_errors(request, form)
        return
    Customer.objects.create(**form.cleaned_data)
    messages.success(request, "مشتری جدید با موفقیت اضافه شد.")


def _edit_customer(request):
    customer = get_object_or_404(Customer, id=_int_or_none(request.POST.get("customer_id")))
    form = CustomerForm(request.POST)
    if not form.is_valid():
        flash_form_errors(request, form)
        return
    for name, value in form.cleaned_data.items():
        setattr(customer, name, value)
    customer.save()
    messages.success(request, "اطلاعات مشتری ویرایش شد.")


def _add_payment(request):
    customer = get_object_or_404(Customer, id=_int_or_none(request.POST.get("customer_id")))
    form = PaymentForm(request.POST)
    if not form.is_valid():
        flash_form_errors(request, form)
        return
    data = form.cleaned_data
    try:
        receive_customer_payment(
            customer=customer,
            receiver=data["received_by"],
            amount=data["payment_amount"],
            date=data["date"],
            recorded_by=request.user,
        )
    except BusinessRuleError as exc:
        flash_rule_error(request, exc)
        return
    messages.success(
        request,
        f"پرداخت {fa_money(data['payment_amount'])} تومان برای مشتری {customer.name} ثبت شد.",
    )


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


POST_ACTIONS = {
    "add_customer": _add_customer,
    "edit_customer": _edit_customer,
    "add_payment": _add_payment,
}


@login_required
def customer_list(request):
    if request.method == "POST":
        for key, handler in POST_ACTIONS.items():
            if key in request.POST:
                handler(request)
                break
        return redirect("customers")

    query = (request.GET.get("q") or "").strip()
    customers = Customer.objects.all().order_by("name")
    if query:
        customers = customers.filter(name__icontains=query)

    customers = customers.annotate(
        invoice_total=Coalesce(Sum("invoice__total_price"), 0),
        invoice_paid=Coalesce(Sum("invoice__amount_paid"), 0),
    ).prefetch_related(
        Prefetch(
            "invoice_set",
            queryset=Invoice.objects.select_related("design").order_by("-date", "-id"),
            to_attr="recent_invoices",
        )
    )

    customer_data, invoices_by_customer = [], {}
    for customer in customers:
        debt = customer.invoice_total - customer.invoice_paid
        # JSON consumed by the static form drawers (see static/js/app.js, openFormTemplate)
        customer.edit_fill = json.dumps(
            {
                "edit_customer": "1",
                "customer_id": str(customer.id),
                "name": customer.name,
                "phone": customer.phone,
                "address": customer.address or "",
                "heading": "ویرایش مشتری",
            },
            ensure_ascii=False,
        )
        customer.payment_fill = json.dumps(
            {
                "customer_id": str(customer.id),
                "heading": f"ثبت پرداخت · {customer.name}",
                "debt_text": toman(debt),
            },
            ensure_ascii=False,
        )
        customer_data.append(
            {
                "customer": customer,
                "total_invoice": customer.invoice_total,
                "total_paid": customer.invoice_paid,
                "total_debt": customer.invoice_total - customer.invoice_paid,
            }
        )
        invoices_by_customer[customer.id] = customer.recent_invoices

    return render(
        request,
        "customers/list.html",
        {
            "customer_data": customer_data,
            "customers": customers,
            "invoices_by_customer": invoices_by_customer,
            "users": User.objects.all(),
        },
    )


@login_required
def ajax_customer_search(request):
    """Type-ahead data: id/text (Select2-compatible) plus phone and current debt."""
    term = request.GET.get("term", "").strip()
    customers = (
        Customer.objects.filter(name__icontains=term)
        .annotate(debt=Coalesce(Sum("invoice__remaining_debt"), 0))
        .order_by("name")[:15]
    )
    return JsonResponse(
        {
            "results": [
                {"id": c.id, "text": c.name, "phone": c.phone, "debt": c.debt} for c in customers
            ]
        }
    )
