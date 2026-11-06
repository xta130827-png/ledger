"""
录入表单。

联动：餐厅 → 档口 → 供应商 → 产品（冲销没有档口：供应商 → 产品）。
每个下拉框的可选范围由上一级的值决定，提交时 Django 自动校验"所选的值在不在范围内"，
所以绕过页面直接提交，也选不到非指定供应商的产品。
"""

from django import forms
from django.urls import reverse
from django.utils import timezone

from core.forms import apply_bootstrap
from masterdata import choices
from masterdata.models import Restaurant, Stall, Supplier

from .models import Purchase, Sale, Writeoff

DATE_WIDGET = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class EntryForm(forms.ModelForm):
    """录入表单的公共部分。子类设置 KEEP_FIELDS 和 ROWS。"""

    # 保存后保留这些字段，方便连续录入
    KEEP_FIELDS: list[str]
    # 页面上每一行放哪些字段
    ROWS: list[list[str]]

    supplier = forms.ModelChoiceField(Supplier.objects.none(), label="供应商")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_choices()
        self.fields["product"].label_from_instance = str
        self.setup_htmx()
        self.setup_styles()

    @classmethod
    def initial_from(cls, params) -> dict:
        """从 URL 参数恢复上次保留的字段。"""
        initial = {name: params[name] for name in cls.KEEP_FIELDS if params.get(name)}
        initial.setdefault("date", timezone.localdate())
        return initial

    def keep_params(self) -> dict:
        """保存成功后要带到下一次录入的字段（URL 参数）。"""
        params = {}
        for name in self.KEEP_FIELDS:
            value = self.cleaned_data.get(name)
            params[name] = value.isoformat() if name == "date" else getattr(value, "pk", value)
        return params

    def selected(self, name):
        """某个字段当前的值（提交的数据或初始值），用来决定下一级的可选范围。"""
        if self.is_bound:
            return self.data.get(self.add_prefix(name))
        return self.initial.get(name)

    def setup_choices(self):
        self.fields["product"].queryset = choices.products_of(self.selected("supplier"))

    def setup_htmx(self):
        """下拉框改变时，用 htmx 刷新下一级的选项。"""
        self.chain("supplier", "htmx:product_options", "product")
        amount_attrs = {
            "hx-get": reverse("htmx:amount_preview"),
            "hx-trigger": "input changed delay:300ms",
            "hx-target": "#amount-preview",
            "hx-include": "#id_qty, #id_unit_price",
        }
        self.fields["qty"].widget.attrs.update(amount_attrs)
        self.fields["unit_price"].widget.attrs.update(amount_attrs)

    def chain(self, name, url_name, target):
        # 上一级刷新了我的选项（htmx:afterSwap）时，我也要接着刷新下一级
        self.fields[name].widget.attrs.update({
            "hx-get": reverse(url_name),
            "hx-target": f"#id_{target}",
            "hx-trigger": "change, htmx:afterSwap",
        })

    def setup_styles(self):
        apply_bootstrap(self)
        # 已经选好供应商（连续录入）时，光标直接放在产品上
        if not self.is_bound and self.selected("supplier"):
            self.fields["product"].widget.attrs["autofocus"] = True

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                self.fields[name].widget.attrs["class"] += " is-invalid"

    def rows(self):
        return [[self[name] for name in row] for row in self.ROWS]


class StallEntryForm(EntryForm):
    """进货、销售：餐厅 → 档口 → 供应商 → 产品。"""

    KEEP_FIELDS = ["date", "restaurant", "stall", "supplier"]

    restaurant = forms.ModelChoiceField(Restaurant.objects.none(), label="餐厅")

    def setup_choices(self):
        super().setup_choices()
        restaurants = choices.active_restaurants()
        self.fields["restaurant"].queryset = restaurants
        self.fields["restaurant"].choices = [("", "---------")] + choices.restaurant_choices(restaurants)
        self.fields["stall"].queryset = choices.stalls_of(self.selected("restaurant"))
        self.fields["stall"].label_from_instance = lambda stall: stall.name
        self.fields["supplier"].queryset = choices.suppliers_of(self.selected("stall"))

    def setup_htmx(self):
        super().setup_htmx()
        self.fields["restaurant"].widget.attrs.update({
            "hx-get": reverse("htmx:stall_options"),
            "hx-target": "#id_stall",
            "hx-trigger": "change",
        })
        self.chain("stall", "htmx:supplier_options", "supplier")

    def clean(self):
        cleaned = super().clean()
        stall, product = cleaned.get("stall"), cleaned.get("product")
        # 下拉框的范围已经保证了这一点，这里再明确检查一次
        if stall and product and not stall.suppliers.filter(pk=product.supplier_id).exists():
            self.add_error("product", "该产品的供应商不是这个档口的指定供应商。")
        return cleaned


class PurchaseEntryForm(StallEntryForm):
    ROWS = [
        ["date", "restaurant", "stall", "supplier"],
        ["product", "qty", "unit_price"],
        ["pay_method", "pay_date", "invoice_type", "note"],
    ]

    class Meta:
        model = Purchase
        fields = ["date", "stall", "product", "qty", "unit_price",
                  "pay_method", "pay_date", "invoice_type", "note"]
        widgets = {"date": DATE_WIDGET, "pay_date": DATE_WIDGET}

    def setup_htmx(self):
        super().setup_htmx()
        # 给 static/js/entry.js 用：选"已付款"时付款日期默认填今天
        self.fields["pay_method"].widget.attrs["data-unpaid"] = Purchase.PayMethod.UNPAID
        self.fields["pay_date"].widget.attrs["data-today"] = timezone.localdate().isoformat()


class SaleEntryForm(StallEntryForm):
    ROWS = [
        ["date", "restaurant", "stall", "supplier"],
        ["product", "qty", "unit_price", "note"],
    ]

    class Meta:
        model = Sale
        fields = ["date", "stall", "product", "qty", "unit_price", "note"]
        widgets = {"date": DATE_WIDGET}


class WriteoffEntryForm(EntryForm):
    """冲销不关联档口：供应商 → 产品。"""

    KEEP_FIELDS = ["date", "supplier"]
    ROWS = [
        ["date", "type", "supplier"],
        ["product", "qty", "unit_price", "note"],
    ]

    class Meta:
        model = Writeoff
        fields = ["date", "type", "product", "qty", "unit_price", "note"]
        widgets = {"date": DATE_WIDGET}

    def setup_choices(self):
        super().setup_choices()
        self.fields["supplier"].queryset = choices.active_suppliers()


# ---- Admin 批量修改 ----

class PaymentForm(forms.Form):
    pay_method = forms.ChoiceField(label="付款方式", choices=Purchase.PayMethod.choices)
    pay_date = forms.DateField(
        label="付款日期", required=False, initial=timezone.localdate, widget=DATE_WIDGET,
        help_text="付款方式为“未付款”时忽略。",
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("pay_method") == Purchase.PayMethod.UNPAID:
            cleaned["pay_date"] = None
        elif not cleaned.get("pay_date"):
            self.add_error("pay_date", "已付款时必须填写付款日期。")
        return cleaned


class InvoiceTypeForm(forms.Form):
    invoice_type = forms.ChoiceField(label="开票类型", choices=Purchase.InvoiceType.choices)
