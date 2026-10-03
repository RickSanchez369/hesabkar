import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render

from core.forms import DesignForm, StoneForm, TransactionForm
from core.models import Design, InventoryTransaction, Stone
from core.templatetags.ui import jdate, qty

from .common import flash_form_errors, flash_rule_error


def _get_or_flash(request, model, pk, not_found):
    try:
        return model.objects.get(pk=int(pk))
    except (TypeError, ValueError, model.DoesNotExist):
        messages.error(request, not_found)
        return None


def _add_stone(request):
    form = StoneForm(request.POST)
    if not form.is_valid():
        return flash_form_errors(request, form)
    Stone.objects.create(**form.cleaned_data)
    messages.success(request, "سنگ جدید ثبت شد.")


def _edit_stone(request):
    stone = _get_or_flash(request, Stone, request.POST.get("edit_stone"), "سنگ موردنظر یافت نشد.")
    if stone is None:
        return
    form = StoneForm(request.POST)
    if not form.is_valid():
        return flash_form_errors(request, form)
    for name, value in form.cleaned_data.items():
        setattr(stone, name, value)
    stone.save(update_fields=list(form.cleaned_data))
    messages.success(request, "سنگ با موفقیت ویرایش شد.")


def _add_design(request):
    form = DesignForm(request.POST)
    if not form.is_valid():
        return flash_form_errors(request, form)
    Design.objects.create(**form.cleaned_data)
    messages.success(request, "طرح جدید ثبت شد.")


def _edit_design(request):
    design = _get_or_flash(
        request, Design, request.POST.get("edit_design"), "طرح موردنظر یافت نشد."
    )
    if design is None:
        return
    form = DesignForm(request.POST)
    if not form.is_valid():
        return flash_form_errors(request, form)
    design.title = form.cleaned_data["title"]
    try:
        design.save()
    except ValidationError as exc:
        return flash_rule_error(request, exc)
    messages.success(request, "طرح با موفقیت ویرایش شد.")


def _add_transaction(request):
    form = TransactionForm(request.POST)
    if not form.is_valid():
        return flash_form_errors(request, form)
    InventoryTransaction.objects.create(**form.cleaned_data)
    messages.success(request, "تراکنش با موفقیت ثبت شد.")


def _edit_transaction(request):
    tx = _get_or_flash(
        request,
        InventoryTransaction,
        request.POST.get("edit_transaction"),
        "تراکنش موردنظر یافت نشد.",
    )
    if tx is None:
        return
    form = TransactionForm(request.POST)
    if not form.is_valid():
        return flash_form_errors(request, form)
    for name, value in form.cleaned_data.items():
        setattr(tx, name, value)
    tx.save()
    messages.success(request, "تراکنش با موفقیت ویرایش شد.")


POST_ACTIONS = {
    "edit_stone": _edit_stone,
    "edit_design": _edit_design,
    "edit_transaction": _edit_transaction,
    "add_stone": _add_stone,
    "add_design": _add_design,
    "add_transaction": _add_transaction,
}


@login_required
def inventory_list(request):
    if request.method == "POST":
        for key, handler in POST_ACTIONS.items():
            if key in request.POST:
                handler(request)
                break
        return redirect("inventory")

    stones = list(Stone.objects.all().order_by("name"))
    designs = list(Design.objects.all().order_by("title"))
    transactions = list(
        InventoryTransaction.objects.select_related("stone").order_by("-date", "-id")
    )

    # JSON consumed by the static form drawers (see static/js/app.js, openFormTemplate)
    def fill(**data):
        return json.dumps(data, ensure_ascii=False)

    for stone in stones:
        stone.fill = fill(edit_stone=str(stone.id), name=stone.name,
                          price_per_box_usd=str(stone.price_per_box_usd), heading="ویرایش سنگ")  # fmt: skip
        stone.stock_percent = max(0, min(100, int(stone.stock_box * 100 / 30)))
    for design in designs:
        design.fill = fill(edit_design=str(design.id), title=design.title, heading="ویرایش طرح")
    for tx in transactions:
        tx.fill = fill(edit_transaction=str(tx.id), stone=str(tx.stone_id), type=tx.type,
                       quantity_box=qty(tx.quantity_box), date=jdate(tx.date), heading="ویرایش تراکنش")  # fmt: skip

    return render(
        request,
        "inventory/list.html",
        {"stones": stones, "designs": designs, "transactions": transactions},
    )
