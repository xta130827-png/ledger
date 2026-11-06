"""
金额、数量字段：数据库里存整数，Python 里是 Decimal。

- MoneyField：单位"分"，2 位小数，Decimal("12.50") ⇄ 1250
- QuantityField：单位"千分之一"，3 位小数，Decimal("2.5") ⇄ 2500

不接受 float；超过允许的小数位数时报错，不偷偷四舍五入。
"""

from decimal import Decimal, InvalidOperation

from django import forms
from django.core.exceptions import ValidationError
from django.db import models


class ScaledDecimalField(models.IntegerField):
    """把固定小数位数的 Decimal 存成整数。子类设置 decimal_places。"""

    decimal_places: int
    # 表单里允许的总位数（整数部分 + 小数部分）
    max_digits = 12

    def to_decimal(self, value) -> Decimal | None:
        """把各种输入转成 Decimal，并检查小数位数。出错时抛 ValidationError。"""
        if value is None or value == "":
            return None
        if isinstance(value, float):
            # float 无法精确表示 0.1 这类数，直接拒绝，避免误差悄悄进入账目
            raise TypeError(f"{self.__class__.__name__} 不接受 float，请使用 Decimal：{value!r}")
        if isinstance(value, bool):
            raise TypeError(f"{self.__class__.__name__} 不接受 bool：{value!r}")
        try:
            result = value if isinstance(value, Decimal) else Decimal(str(value).strip())
        except InvalidOperation:
            raise ValidationError(f"“{value}”不是有效的数字。", code="invalid")
        if not result.is_finite():
            raise ValidationError(f"“{value}”不是有效的数字。", code="invalid")
        if result != result.quantize(Decimal(1).scaleb(-self.decimal_places)):
            raise ValidationError(
                f"最多 {self.decimal_places} 位小数：{value}", code="max_decimal_places"
            )
        return result

    # ---- Python → 数据库 ----
    def get_prep_value(self, value):
        if hasattr(value, "resolve_expression"):
            return value
        value = self.to_decimal(value)
        if value is None:
            return None
        return int(value.scaleb(self.decimal_places))

    # ---- 数据库 → Python ----
    def from_db_value(self, value, expression, connection):
        if value is None:
            return None
        return Decimal(int(value)).scaleb(-self.decimal_places)

    def to_python(self, value):
        return self.to_decimal(value)

    def value_to_string(self, obj):
        value = self.value_from_object(obj)
        return "" if value is None else str(value)

    def formfield(self, **kwargs):
        return super().formfield(
            **{
                "form_class": forms.DecimalField,
                "max_digits": self.max_digits,
                "decimal_places": self.decimal_places,
                **kwargs,
            }
        )


class MoneyField(ScaledDecimalField):
    """金额、单价，数据库里存整数分。"""

    decimal_places = 2


class QuantityField(ScaledDecimalField):
    """数量，数据库里存整数千分之一。"""

    decimal_places = 3

    def from_db_value(self, value, expression, connection):
        # 去掉末尾的 0，显示成 10、2.5，而不是 10.000、2.500（数值不变）
        value = super().from_db_value(value, expression, connection)
        if value is None:
            return None
        if value == value.to_integral_value():
            return value.quantize(Decimal(1))
        return value.normalize()
