from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.http import content_disposition_header

from .export import table_to_xlsx
from .forms import InventoryFilterForm, PayablesFilterForm, PurchaseFilterForm, SalesFilterForm
from .services import reports

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _report(request, title, form_class, build, export_url, export):
    """四个统计页共用：解析筛选条件 → 生成 Table → 显示网页或导出 Excel。"""
    form = form_class.from_request(request)
    table = None
    if form.is_valid():
        table = build(form)
        table.filters = form.describe()

    if export and table is not None:
        filename = f"{table.title}-{timezone.localdate():%Y%m%d}.xlsx"
        return HttpResponse(table_to_xlsx(table), content_type=XLSX, headers={
            "Content-Disposition": content_disposition_header(as_attachment=True, filename=filename),
        })
    return render(request, "reports/report.html", {
        "title": title, "form": form, "table": table, "export_url": export_url,
    })


def inventory(request, export=False):
    return _report(request, "库存", InventoryFilterForm, lambda form: reports.inventory_report(form.cleaned_data),
                   "reports:inventory_export", export)


def purchases(request, export=False):
    return _report(
        request, "进货统计", PurchaseFilterForm,
        lambda form: reports.purchase_report(form.cleaned_data, form.current_view),
        "reports:purchases_export", export,
    )


def payables(request, export=False):
    return _report(request, "应付汇总", PayablesFilterForm, lambda form: reports.payables_report(form.cleaned_data),
                   "reports:payables_export", export)


def sales(request, export=False):
    return _report(
        request, "销售统计", SalesFilterForm,
        lambda form: reports.sales_report(form.cleaned_data, form.current_view, form.has_location),
        "reports:sales_export", export,
    )
