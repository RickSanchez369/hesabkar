from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from core.forms import DateRangeForm, ExpenseForm
from core.models import Expense
from core.services.reports import filter_by_dates

from .common import flash_form_errors

User = get_user_model()


def _add_expense(request):
    form = ExpenseForm(request.POST)
    if not form.is_valid():
        return flash_form_errors(request, form)
    data = form.cleaned_data
    Expense.objects.create(
        date=data["date"],
        user=data["user"] or request.user,
        amount=data["amount"],
        note=data["note"],
    )
    messages.success(request, "هزینه جدید با موفقیت ثبت شد.")


@login_required
def expense_list(request):
    if request.method == "POST":
        if "add_expense" in request.POST:
            _add_expense(request)
        return redirect("expenses")

    start, end = DateRangeForm(request.GET).range()
    expenses = filter_by_dates(Expense.objects.select_related("user"), start, end).order_by(
        "-date", "-id"
    )
    return render(
        request, "expenses/list.html", {"expenses": expenses, "users": User.objects.all()}
    )
