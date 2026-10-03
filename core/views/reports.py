from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from core.forms import DateRangeForm, ReportForm
from core.models import FinancialReport
from core.services import exports, reports

from .common import flash_form_errors

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _saved_report_or_none(request, raw_id):
    try:
        return FinancialReport.objects.select_related("created_by").get(pk=int(raw_id))
    except (TypeError, ValueError, FinancialReport.DoesNotExist):
        messages.error(request, "گزارش موردنظر یافت نشد.")
        return None


@login_required
def financial_report(request):
    if request.method == "POST":
        form = ReportForm(request.POST)
        if not form.is_valid():
            flash_form_errors(request, form)
            return redirect("financial")
        data = form.cleaned_data
        start, end = sorted([data["start_date"], data["end_date"]])
        saved = reports.create_report(start, end, data["usd_rate"], request.user)
        messages.success(request, "گزارش مالی با موفقیت ذخیره شد.")
        return redirect(f"{reverse('financial')}?report={saved.id}")

    context = {
        "report": None,
        "invoices": [],
        "expenses": [],
        "customers_data": {},
        "users_data": {},
        "total_received": 0,
        "total_unpaid": 0,
        "stone_consumptions": [],
    }
    raw_id = request.GET.get("report")
    if raw_id:
        saved = _saved_report_or_none(request, raw_id)
        if saved is None:
            return redirect("financial")
        report = reports.build_report(saved.start_date, saved.end_date, saved.usd_rate)
        report.saved = saved
        context.update(
            report=report,
            invoices=report.invoices,
            expenses=report.expenses,
            customers_data=report.customers_data,
            users_data=report.users_data,
            total_received=report.total_received,
            total_unpaid=report.total_unpaid,
            stone_consumptions=report.stone_consumptions,
            form_values={
                "start_date": saved.start_date.strftime("%Y/%m/%d"),
                "end_date": saved.end_date.strftime("%Y/%m/%d"),
                "usd_rate": saved.usd_rate,
            },
        )
    return render(request, "financial/list.html", context)


@login_required
def user_report(request):
    form = DateRangeForm(request.GET)
    start, end = form.range()
    return render(
        request,
        "users/report.html",
        {
            "user_data": reports.user_summaries(start, end),
            "start_date": request.GET.get("start_date"),
            "end_date": request.GET.get("end_date"),
        },
    )


@login_required
def export_financial_report_docx(request):
    raw_id = request.GET.get("report")
    if raw_id:
        saved = _saved_report_or_none(request, raw_id)
    else:
        saved = (
            FinancialReport.objects.select_related("created_by")
            .order_by("-created_at", "-id")
            .first()
        )
        if saved is None:
            messages.error(request, "هیچ گزارشی برای چاپ وجود ندارد.")
    if saved is None:
        return redirect("financial")

    data = reports.build_report(saved.start_date, saved.end_date, saved.usd_rate)
    data.saved = saved
    response = HttpResponse(content_type=DOCX_TYPE)
    response["Content-Disposition"] = exports.content_disposition(saved.start_date, saved.end_date)
    exports.build_docx(data).save(response)
    return response
