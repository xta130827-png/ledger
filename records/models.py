"""
业务记录：进货、销售、冲销。

- 记录里不存供应商，通过 product.supplier 得到
- amount = qty × unit_price，在 save() 里计算，不能手动修改
- 只做软删除（is_deleted），默认 Manager 过滤掉已删除的记录
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.fields import MoneyField, QuantityField
from core.money import compute_amount
from masterdata.models import Product, Stall


class RecordQuerySet(models.QuerySet):
    def delete(self):
        """软删除：只打标记。Admin 的批量删除也走这里。"""
        count = self.update(is_deleted=True, updated_at=timezone.now())
        return count, {self.model._meta.label: count}


class NotDeletedManager(models.Manager.from_queryset(RecordQuerySet)):
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class Record(models.Model):
    """三种记录的公共字段。"""

    date = models.DateField("日期")
    product = models.ForeignKey(
        Product, models.PROTECT, related_name="%(class)ss", verbose_name="产品"
    )
    qty = QuantityField("数量")
    unit_price = MoneyField("单价")
    amount = MoneyField("金额", editable=False)
    note = models.CharField("备注", max_length=200, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("修改时间", auto_now=True)
    is_deleted = models.BooleanField("已删除", default=False)

    # 第一个 Manager 是默认 Manager（Admin、关联查询都用它）
    objects = NotDeletedManager()
    all_objects = RecordQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.date} {self.product} {self.qty} × {self.unit_price} = {self.amount}"

    @property
    def supplier(self):
        return self.product.supplier

    def delete(self, *args, **kwargs):
        """软删除：只打标记，记录仍然保留在数据库里。"""
        self.is_deleted = True
        self.save(update_fields=["is_deleted", "updated_at"])
        return 1, {self._meta.label: 1}

    def save(self, *args, **kwargs):
        qty = self._meta.get_field("qty").to_python(self.qty)
        unit_price = self._meta.get_field("unit_price").to_python(self.unit_price)
        self.amount = compute_amount(qty, unit_price)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and {"qty", "unit_price"} & set(update_fields):
            kwargs["update_fields"] = {*update_fields, "amount"}
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.unit_price is not None and self.unit_price < 0:
            raise ValidationError({"unit_price": "单价不能小于 0。"})


class Purchase(Record):
    class PayMethod(models.TextChoices):
        CORPORATE = "corporate", "公户"
        WECHAT = "wechat", "微信"
        CASH = "cash", "现金"
        UNPAID = "unpaid", "未付款"

    class InvoiceType(models.TextChoices):
        NORMAL = "normal", "普票"
        SPECIAL = "special", "专票"
        NONE = "none", "未开票"

    stall = models.ForeignKey(
        Stall, models.PROTECT, related_name="purchases", verbose_name="档口"
    )
    pay_method = models.CharField(
        "付款方式", max_length=10, choices=PayMethod.choices, default=PayMethod.UNPAID
    )
    pay_date = models.DateField("付款日期", null=True, blank=True)
    invoice_type = models.CharField(
        "开票类型", max_length=10, choices=InvoiceType.choices, default=InvoiceType.NONE
    )

    class Meta(Record.Meta):
        verbose_name = verbose_name_plural = "进货"
        constraints = [
            models.CheckConstraint(
                condition=Q(qty__gt=0),
                name="purchase_qty_positive",
                violation_error_message="数量必须大于 0。",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name="purchase_unit_price_non_negative",
                violation_error_message="单价不能小于 0。",
            ),
            # 未付款 ⇔ 没有付款日期
            models.CheckConstraint(
                condition=Q(pay_method="unpaid", pay_date__isnull=True)
                | (~Q(pay_method="unpaid") & Q(pay_date__isnull=False)),
                name="purchase_pay_date_matches_method",
                violation_error_message="未付款时不能有付款日期；已付款时必须填写付款日期。",
            ),
        ]

    @property
    def is_paid(self) -> bool:
        return self.pay_method != self.PayMethod.UNPAID

    def clean(self):
        super().clean()
        if self.qty is not None and self.qty <= 0:
            raise ValidationError({"qty": "数量必须大于 0。"})
        if not self.is_paid:
            self.pay_date = None
        elif self.pay_date is None:
            raise ValidationError({"pay_date": "已付款时必须填写付款日期。"})


class Sale(Record):
    stall = models.ForeignKey(
        Stall, models.PROTECT, related_name="sales", verbose_name="档口"
    )

    class Meta(Record.Meta):
        verbose_name = verbose_name_plural = "销售"
        constraints = [
            models.CheckConstraint(
                condition=Q(qty__gt=0),
                name="sale_qty_positive",
                violation_error_message="数量必须大于 0。",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name="sale_unit_price_non_negative",
                violation_error_message="单价不能小于 0。",
            ),
        ]

    def clean(self):
        super().clean()
        if self.qty is not None and self.qty <= 0:
            raise ValidationError({"qty": "数量必须大于 0。"})


class Writeoff(Record):
    """冲销：损耗、退货等。数量可以是负数（盘点时实际比系统多）。不关联档口。"""

    class Type(models.TextChoices):
        LOSS = "loss", "损耗"
        RETURN = "return", "退货"
        OTHER = "other", "其他"

    type = models.CharField("类型", max_length=10, choices=Type.choices)

    class Meta(Record.Meta):
        verbose_name = verbose_name_plural = "冲销"
        constraints = [
            models.CheckConstraint(
                condition=~Q(qty=0),
                name="writeoff_qty_non_zero",
                violation_error_message="数量不能为 0。",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name="writeoff_unit_price_non_negative",
                violation_error_message="单价不能小于 0。",
            ),
        ]

    def clean(self):
        super().clean()
        if self.qty is not None and self.qty == 0:
            raise ValidationError({"qty": "数量不能为 0。"})
        needs_note = self.type == self.Type.OTHER or (self.qty is not None and self.qty < 0)
        if needs_note and not self.note.strip():
            raise ValidationError({"note": "类型为“其他”或数量为负数时，必须填写备注。"})
