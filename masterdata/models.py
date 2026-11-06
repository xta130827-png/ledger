"""
基础资料：学校 → 餐厅 → 档口；供应商 → 产品。

外键一律 PROTECT：被引用的资料不能删除，只能停用（active=False）。
停用后不出现在录入页的下拉框里，历史记录照常显示。
"""

from django.db import models


class School(models.Model):
    name = models.CharField("名称", max_length=50, unique=True)
    active = models.BooleanField("启用", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "学校"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Restaurant(models.Model):
    school = models.ForeignKey(
        School, models.PROTECT, related_name="restaurants", verbose_name="学校"
    )
    name = models.CharField("名称", max_length=50)
    active = models.BooleanField("启用", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "餐厅"
        ordering = ["school__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="uniq_restaurant_name"),
        ]

    def __str__(self):
        return self.name


class Supplier(models.Model):
    short_name = models.CharField("简称", max_length=50, unique=True)
    full_name = models.CharField("全称", max_length=100, blank=True)
    tax_no = models.CharField("税号", max_length=30, blank=True)
    phone = models.CharField("电话", max_length=30, blank=True)
    bank_account = models.CharField("银行账号", max_length=50, blank=True)
    bank_name = models.CharField("开户行", max_length=100, blank=True)
    active = models.BooleanField("启用", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "供应商"
        ordering = ["short_name"]

    def __str__(self):
        return self.short_name


class Stall(models.Model):
    restaurant = models.ForeignKey(
        Restaurant, models.PROTECT, related_name="stalls", verbose_name="餐厅"
    )
    name = models.CharField("名称", max_length=50)
    address = models.CharField("地址", max_length=100, blank=True)
    note = models.CharField("备注", max_length=200, blank=True)
    # 指定供应商：录入时只能选这些供应商的产品（只约束新录入的记录）
    suppliers = models.ManyToManyField(
        Supplier, related_name="stalls", blank=True, verbose_name="指定供应商"
    )
    active = models.BooleanField("启用", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "档口"
        ordering = ["restaurant__school__name", "restaurant__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["restaurant", "name"], name="uniq_stall_name"),
        ]

    def __str__(self):
        return f"{self.restaurant.name} {self.name}"


class Product(models.Model):
    """同款货换一家供应商，就是另一个产品。"""

    supplier = models.ForeignKey(
        Supplier, models.PROTECT, related_name="products", verbose_name="供应商"
    )
    name = models.CharField("品名", max_length=50)
    spec = models.CharField("规格", max_length=50, blank=True)
    unit = models.CharField("单位", max_length=10)
    active = models.BooleanField("启用", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "产品"
        ordering = ["supplier__short_name", "name", "spec"]
        constraints = [
            models.UniqueConstraint(
                fields=["supplier", "name", "spec", "unit"], name="uniq_product"
            ),
        ]

    def __str__(self):
        spec = f"（{self.spec}）" if self.spec else ""
        return f"{self.name}{spec}/{self.unit}"

    def is_referenced(self) -> bool:
        """是否已经被业务记录（包括已删除的记录）引用。"""
        return (
            self.purchases(manager="all_objects").exists()
            or self.sales(manager="all_objects").exists()
            or self.writeoffs(manager="all_objects").exists()
        )
