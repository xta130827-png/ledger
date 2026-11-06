"""
统计页的筛选表单（GET）。

报表要能查到已停用的资料（历史记录照常显示），所以下拉框列出全部资料，停用的加标记。
学校 / 餐厅 / 档口不做联动，而是分组显示；三者同时选时按"且"筛选。
"""

from django import forms
from django.utils import timezone

from core.forms import apply_bootstrap
from masterdata import choices
from masterdata.models import Restaurant, School, Stall, Supplier
from records.models import Purchase

DATE_WIDGET = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class ReportFilterForm(forms.Form):
    # 汇总方式，页面上显示成标签页：[(值, 名称), ...]；为空表示没有标签页
    VIEWS: list[tuple[str, str]] = []

    view = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_bootstrap(self)

    @classmethod
    def defaults(cls) -> dict:
        """第一次打开页面（URL 没有参数）时的筛选条件。"""
        return {"view": cls.VIEWS[0][0]} if cls.VIEWS else {}

    @classmethod
    def from_request(cls, request):
        form = cls(request.GET or cls.defaults())
        form.is_valid()
        return form

    @property
    def current_view(self) -> str:
        values = [value for value, _ in self.VIEWS]
        view = self.cleaned_data.get("view") if hasattr(self, "cleaned_data") else None
        return view if view in values else (values[0] if values else "")

    def describe(self) -> list[str]:
        """筛选条件的文字描述，写进导出的 Excel。"""
        lines = []
        for name, field in self.fields.items():
            value = self.cleaned_data.get(name)
            if name == "view" or value in (None, "", False):
                continue
            if isinstance(field, forms.ChoiceField) and not isinstance(field, forms.ModelChoiceField):
                value = dict(field.choices).get(value, value)
            elif value is True:
                value = "是"
            lines.append(f"{field.label}：{value}")
        if self.VIEWS:
            lines.append(f"视图：{dict(self.VIEWS)[self.current_view]}")
        return lines


class DateRangeForm(ReportFilterForm):
    field_order = ["start", "end"]

    start = forms.DateField(label="开始日期", required=False, widget=DATE_WIDGET)
    end = forms.DateField(label="结束日期", required=False, widget=DATE_WIDGET)

    @classmethod
    def defaults(cls):
        today = timezone.localdate()
        return {**super().defaults(), "start": today.replace(day=1), "end": today}

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start"), cleaned.get("end")
        if start and end and start > end:
            self.add_error("end", "结束日期不能早于开始日期。")
        return cleaned


class LocationForm(forms.Form):
    school = forms.ModelChoiceField(School.objects.all(), label="学校", required=False, empty_label="全部")
    restaurant = forms.ModelChoiceField(Restaurant.objects.all(), label="餐厅", required=False)
    stall = forms.ModelChoiceField(Stall.objects.all(), label="档口", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["restaurant"].choices = [("", "全部")] + choices.restaurant_choices()
        self.fields["stall"].choices = [("", "全部")] + choices.stall_choices()

    @property
    def has_location(self) -> bool:
        return any(self.cleaned_data.get(name) for name in ("school", "restaurant", "stall"))


def supplier_field():
    return forms.ModelChoiceField(Supplier.objects.all(), label="供应商", required=False, empty_label="全部")


def with_all(choices_):
    return [("", "全部"), *choices_]


class InventoryFilterForm(ReportFilterForm):
    as_of = forms.DateField(label="截止日期", required=False, widget=DATE_WIDGET,
                            help_text="留空表示截止到现在")
    supplier = supplier_field()
    hide_zero = forms.BooleanField(label="隐藏库存为 0 的产品", required=False)

    @classmethod
    def defaults(cls):
        return {**super().defaults(), "hide_zero": "on"}


class PurchaseFilterForm(DateRangeForm, LocationForm):
    VIEWS = [("detail", "明细"), ("supplier", "按供应商汇总"), ("stall", "按档口汇总")]

    supplier = supplier_field()
    pay_method = forms.ChoiceField(label="付款方式", required=False,
                                   choices=with_all(Purchase.PayMethod.choices))
    invoice_type = forms.ChoiceField(label="开票类型", required=False,
                                     choices=with_all(Purchase.InvoiceType.choices))


class PayablesFilterForm(DateRangeForm):
    supplier = supplier_field()

    @classmethod
    def defaults(cls):
        # 应付款是累计的：默认不限开始日期，看到目前为止所有未付款
        return {"end": timezone.localdate()}


class SalesFilterForm(DateRangeForm, LocationForm):
    VIEWS = [("detail", "明细"), ("stall", "按档口汇总"), ("supplier", "按供应商汇总"),
             ("product", "按产品汇总")]

    supplier = supplier_field()
    include_writeoffs = forms.BooleanField(label="包含冲销", required=False)

    @classmethod
    def defaults(cls):
        return {**super().defaults(), "include_writeoffs": "on"}

