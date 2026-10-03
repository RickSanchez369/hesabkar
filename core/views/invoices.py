import jdatetime
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from core.exceptions import BusinessRuleError
from core.forms import EditInvoiceForm, InvoiceForm
from core.htmx import htmx_target, hx_redirect, is_htmx
from core.models import Customer, Design, Invoice, Stone
from core.services import invoices as invoice_service
from core.templatetags.ui import jdate, qty, toman

from .common import flash_form_errors, flash_rule_error

User = get_user_model()
PAGE_SIZE = 20

STATUS_FILTERS = [
    ("all", "همه"),
    ("owing", "بدهکار"),
    ("check", "چک باز"),
    ("paid", "تسویه"),
]


# --------------------------------------------------------------------------- helpers
def decorate(invoices, today=None):
    """Attach display state to each invoice: status (paid/part/open/late) and days to check due."""
    today = today or jdatetime.date.today()
    for invoice in invoices:
        invoice.days_to_due = None
        if invoice.remaining_debt == 0:
            invoice.status = "paid"
        elif invoice.payment_type == Invoice.CHECK and invoice.check_due_date:
            invoice.days_to_due = (invoice.check_due_date - today).days
            invoice.status = "late" if invoice.days_to_due < 0 else "part"
            if invoice.amount_paid == 0 and invoice.status != "late":
                invoice.status = "open"
        else:
            invoice.status = "part" if invoice.amount_paid > 0 else "open"
    return invoices


def filter_invoices(queryset, query, status):
    if query:
        queryset = queryset.filter(
            Q(customer__name__icontains=query)
            | Q(invoice_number__icontains=query)
            | Q(design__title__icontains=query)
        )
    if status == "owing":
        queryset = queryset.filter(remaining_debt__gt=0)
    elif status == "check":
        queryset = queryset.filter(payment_type=Invoice.CHECK, remaining_debt__gt=0)
    elif status == "paid":
        queryset = queryset.filter(remaining_debt=0)
    return queryset


def form_values(invoice=None, posted=None, today=None):
    """Strings shown in the form fields (posted values win, then the invoice, then defaults)."""
    if posted is not None:
        keys = [
            "date", "issuer", "customer", "customer_text", "new_customer_name", "new_customer_phone",
            "new_customer_address", "design", "stone", "design_price_per_piece", "quantity",
            "discount", "amount_paid", "payment_type", "check_due_date", "note",
        ]  # fmt: skip
        values = {key: posted.get(key, "") for key in keys}
        values["payment_type"] = values["payment_type"] or "cash"
        return values
    if invoice is not None:
        return {
            "date": jdate(invoice.date),
            "issuer": invoice.issuer_id or "",
            "customer": invoice.customer_id,
            "customer_text": invoice.customer.name,
            "new_customer_name": "",
            "new_customer_phone": "",
            "new_customer_address": "",
            "design": invoice.design_id,
            "stone": invoice.stone_id,
            "design_price_per_piece": toman(invoice.design_price_per_piece),
            "quantity": qty(invoice.quantity),
            "discount": toman(invoice.discount) if invoice.discount else "",
            "amount_paid": toman(invoice.amount_paid) if invoice.amount_paid else "",
            "payment_type": invoice.payment_type,
            "check_due_date": jdate(invoice.check_due_date),
            "note": invoice.note or "",
        }
    today = today or jdatetime.date.today()
    return {
        "date": jdate(today), "issuer": "", "customer": "", "customer_text": "",
        "new_customer_name": "", "new_customer_phone": "", "new_customer_address": "",
        "design": "", "stone": "", "design_price_per_piece": "", "quantity": "۱",
        "discount": "", "amount_paid": "", "payment_type": "cash", "check_due_date": "", "note": "",
    }  # fmt: skip


def render_form(request, *, invoice=None, posted=None, errors=None, status=200):
    editing = invoice is not None
    values = form_values(invoice=invoice, posted=posted)
    if not values["issuer"]:
        values["issuer"] = request.user.id
    context = {
        "editing": editing,
        "invoice": invoice,
        "values": values,
        "errors": errors or {"fields": {}, "summary": []},
        "designs": Design.objects.all(),
        "stones": Stone.objects.all(),
        "users": User.objects.all(),
        "next_number": invoice_service.next_invoice_number(),
        "action": reverse("invoices"),
    }
    return render(request, "invoices/_form.html", context, status=status)


def collect_errors(form=None, rule_error=None):
    fields, summary = {}, []
    if form is not None:
        for name, errs in form.errors.items():
            fields[name] = [str(e) for e in errs]
        summary = [f"{form.fields[n].label}: {'؛ '.join(map(str, e))}" for n, e in form.errors.items() if n in form.fields]  # fmt: skip
    if rule_error is not None:
        summary.append(str(rule_error))
        text = str(rule_error)
        key = "discount" if "تخفیف" in text else "amount_paid"
        fields.setdefault(key, []).append(text)
    return {"fields": fields, "summary": summary}


# --------------------------------------------------------------------------- POST handlers
def _save_invoice(request, editing):
    """Validate and save. -> (invoice | None, form | None, rule_error | None)."""
    invoice = None
    if editing:
        try:
            invoice = get_object_or_404(Invoice, id=int(request.POST.get("invoice_id")))
        except (TypeError, ValueError):
            raise Http404("invoice") from None
    form = (EditInvoiceForm if editing else InvoiceForm)(request.POST)
    if not form.is_valid():
        return None, form, None
    try:
        if editing:
            saved = invoice_service.update_invoice(invoice, form.cleaned_data)
        else:
            saved = invoice_service.create_invoice(form.cleaned_data, request.user)
    except BusinessRuleError as exc:
        return None, None, exc
    return saved, None, None


def _handle_post(request):
    editing = "edit_invoice" in request.POST
    if not editing and "add_invoice" not in request.POST:
        return redirect("invoices")
    invoice, form, rule_error = _save_invoice(request, editing)

    if invoice is not None:
        if editing:
            messages.success(request, f"فاکتور {invoice.invoice_number} با موفقیت ویرایش شد.")
        else:
            messages.success(request, f"فاکتور {invoice.invoice_number} با موفقیت ثبت شد.")
        target = reverse("invoices") + ("?new=1" if "save_next" in request.POST else "")
        return hx_redirect(target) if is_htmx(request) else redirect(target)

    if is_htmx(request):
        existing = None
        if editing:
            existing = Invoice.objects.filter(pk=request.POST.get("invoice_id") or 0).first()
        return render_form(
            request, invoice=existing, posted=request.POST,
            errors=collect_errors(form, rule_error), status=422,
        )  # fmt: skip
    if form is not None:
        flash_form_errors(request, form)
    else:
        flash_rule_error(request, rule_error)
    return redirect("invoices")


# --------------------------------------------------------------------------- views
@login_required
def invoice_new(request):
    if not is_htmx(request):
        return redirect(reverse("invoices") + "?new=1")
    return render_form(request)


@login_required
def invoice_edit(request, pk):
    invoice = get_object_or_404(Invoice.objects.select_related("customer"), pk=pk)
    if not is_htmx(request):
        return redirect("invoices")
    return render_form(request, invoice=invoice)


@login_required
def invoice_list(request):
    if request.method == "POST":
        return _handle_post(request)

    query = (request.GET.get("q") or "").strip()
    status = request.GET.get("status") or "all"
    if status not in dict(STATUS_FILTERS):
        status = "all"

    base = Invoice.objects.select_related("customer", "design", "stone", "issuer")
    invoices = filter_invoices(base, query, status).order_by("-date", "-id")
    totals = invoices.aggregate(
        total=Coalesce(Sum("total_price"), 0), remaining=Coalesce(Sum("remaining_debt"), 0)
    )
    counts = filter_invoices(Invoice.objects.all(), query, "all").aggregate(
        all=Count("id"),
        owing=Count("id", filter=Q(remaining_debt__gt=0)),
        check=Count("id", filter=Q(payment_type=Invoice.CHECK, remaining_debt__gt=0)),
        paid=Count("id", filter=Q(remaining_debt=0)),
    )
    page_obj = Paginator(invoices, PAGE_SIZE).get_page(request.GET.get("page"))
    decorate(page_obj.object_list)

    context = {
        "page_obj": page_obj,
        "invoices": page_obj.object_list,
        "query": query,
        "status": status,
        "status_filters": [(key, label, counts[key]) for key, label in STATUS_FILTERS],
        "totals": totals,
        "result_count": counts[status],
        "customers": Customer.objects.all(),
        "designs": Design.objects.all(),
        "stones": Stone.objects.all(),
        "users": User.objects.all(),
        "open_new": request.GET.get("new") == "1",
    }
    if is_htmx(request) and htmx_target(request) == "invoice-results":
        return render(request, "invoices/_results.html", context)
    return render(request, "invoices/list.html", context)
