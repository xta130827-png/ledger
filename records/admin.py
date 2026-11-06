from django.contrib import admin, messages
from django.db.models import Sum
from django.template.response import TemplateResponse

from masterdata import choices

from . import services
from .forms import InvoiceTypeForm, PaymentForm
from .models import Purchase, Sale, Writeoff


class RecordAdmin(admin.ModelAdmin):
    """三种记录共用。删除是软删除（见 RecordQuerySet.delete / Record.delete）。"""

    date_hierarchy = "date"
    search_fields = ["product__name", "product__supplier__short_name", "note"]
    readonly_fields = ["amount", "created_at", "updated_at"]
    list_per_page = 50

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        field = super().formfield_for_foreignkey(db_field, request, **kwargs)
        # 修改历史记录时要能选到已停用的资料，所以列出全部，按上级分组
        if db_field.name == "product":
            field.choices = [("", "---------")] + choices.product_choices()
        elif db_field.name == "stall":
            field.choices = [("", "---------")] + choices.stall_choices()
        return field

    @admin.display(description="供应商", ordering="product__supplier__short_name")
    def supplier(self, obj):
        return obj.product.supplier


@admin.register(Purchase)
class PurchaseAdmin(RecordAdmin):
    list_display = ["date", "stall", "supplier", "product", "qty", "unit_price", "amount",
                    "pay_method", "pay_date", "invoice_type", "note"]
    list_filter = ["pay_method", "invoice_type", "product__supplier", "stall__restaurant", "stall"]
    list_select_related = ["stall__restaurant", "product__supplier"]
    fields = ["date", "stall", "product", "qty", "unit_price", "amount",
              "pay_method", "pay_date", "invoice_type", "note", "created_at", "updated_at"]
    actions = ["set_payment", "set_invoice_type"]

    @admin.action(description="批量修改付款方式和付款日期")
    def set_payment(self, request, queryset):
        return self._bulk_update(request, queryset, PaymentForm, services.set_payment, "批量修改付款")

    @admin.action(description="批量修改开票类型")
    def set_invoice_type(self, request, queryset):
        return self._bulk_update(
            request, queryset, InvoiceTypeForm, services.set_invoice_type, "批量修改开票类型"
        )

    def _bulk_update(self, request, queryset, form_class, apply, title):
        """先显示确认页（所选记录 + 金额合计 + 表单），点"确认修改"后才真正修改。"""
        if "apply" in request.POST:
            form = form_class(request.POST)
            if form.is_valid():
                count = apply(queryset, **form.cleaned_data)
                self.message_user(request, f"已修改 {count} 条进货记录。", messages.SUCCESS)
                return None  # 回到列表页
        else:
            form = form_class()

        records = queryset.select_related("stall__restaurant", "product__supplier")
        return TemplateResponse(request, "admin/records/purchase/bulk_update.html", {
            **self.admin_site.each_context(request),
            "title": title,
            "opts": self.model._meta,
            "form": form,
            "records": records,
            "total": records.aggregate(total=Sum("amount"))["total"],
            "action": request.POST["action"],
            "action_checkbox_name": admin.helpers.ACTION_CHECKBOX_NAME,
        })


@admin.register(Sale)
class SaleAdmin(RecordAdmin):
    list_display = ["date", "stall", "supplier", "product", "qty", "unit_price", "amount", "note"]
    list_filter = ["product__supplier", "stall__restaurant", "stall"]
    list_select_related = ["stall__restaurant", "product__supplier"]
    fields = ["date", "stall", "product", "qty", "unit_price", "amount",
              "note", "created_at", "updated_at"]


@admin.register(Writeoff)
class WriteoffAdmin(RecordAdmin):
    list_display = ["date", "type", "supplier", "product", "qty", "unit_price", "amount", "note"]
    list_filter = ["type", "product__supplier"]
    list_select_related = ["product__supplier"]
    fields = ["date", "type", "product", "qty", "unit_price", "amount",
              "note", "created_at", "updated_at"]
