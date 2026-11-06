from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import redirect, render

from core.fields import MoneyField, QuantityField
from core.money import compute_amount
from masterdata import choices

from . import services
from .forms import PurchaseEntryForm, SaleEntryForm, WriteoffEntryForm


def _entry(request, form_class, title):
    """三个录入页共用：保存后跳回本页，并保留日期 / 餐厅 / 档口 / 供应商。"""
    if request.method == "POST":
        form = form_class(request.POST)
        if form.is_valid():
            record = form.save()
            messages.success(request, f"已保存：{record}")
            return redirect(f"{request.path}?{urlencode(form.keep_params())}")
    else:
        form = form_class(initial=form_class.initial_from(request.GET))

    model = form_class._meta.model
    return render(request, "records/entry.html", {
        "title": title,
        "form": form,
        "kind": model._meta.model_name,
        "records": services.entered_today(model),
    })


def purchase_entry(request):
    return _entry(request, PurchaseEntryForm, "进货录入")


def sale_entry(request):
    return _entry(request, SaleEntryForm, "销售录入")


def writeoff_entry(request):
    return _entry(request, WriteoffEntryForm, "冲销录入")


# ---- htmx：联动下拉的选项 ----

def _options(request, items):
    return render(request, "records/options.html", {"options": items})


def stall_options(request):
    stalls = choices.stalls_of(request.GET.get("restaurant"))
    return _options(request, [(s.pk, s.name) for s in stalls])


def supplier_options(request):
    suppliers = choices.suppliers_of(request.GET.get("stall"))
    return _options(request, [(s.pk, str(s)) for s in suppliers])


def product_options(request):
    products = choices.products_of(request.GET.get("supplier"))
    return _options(request, [(p.pk, str(p)) for p in products])


def amount_preview(request):
    """输入数量和单价时预览金额。由服务器计算，和保存时的舍入规则完全一致。"""
    try:
        qty = QuantityField().to_python(request.GET.get("qty"))
        unit_price = MoneyField().to_python(request.GET.get("unit_price"))
    except (ValidationError, TypeError):
        return HttpResponse("—")
    if qty is None or unit_price is None:
        return HttpResponse("—")
    return HttpResponse(compute_amount(qty, unit_price))
