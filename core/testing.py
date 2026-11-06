"""测试用的数据工厂。"""

from datetime import date
from decimal import Decimal as D

from masterdata.models import Product, Restaurant, School, Stall, Supplier
from records.models import Purchase, Sale, Writeoff


class Base:
    """一套最小的基础资料：学校 → 餐厅 → 档口（指定了供应商 A），供应商 A 有产品"大米"。"""

    def __init__(self):
        self.school = School.objects.create(name="一中")
        self.restaurant = Restaurant.objects.create(school=self.school, name="一楼")
        self.supplier = Supplier.objects.create(short_name="供应商A")
        self.stall = Stall.objects.create(restaurant=self.restaurant, name="1号档口")
        self.stall.suppliers.add(self.supplier)
        self.product = Product.objects.create(supplier=self.supplier, name="大米", unit="斤")

    def purchase(self, qty, unit_price, day=date(2026, 1, 1), product=None, **kwargs):
        return Purchase.objects.create(
            date=day, stall=self.stall, product=product or self.product,
            qty=D(qty), unit_price=D(unit_price), **kwargs,
        )

    def sale(self, qty, unit_price, day=date(2026, 1, 1), product=None, **kwargs):
        return Sale.objects.create(
            date=day, stall=self.stall, product=product or self.product,
            qty=D(qty), unit_price=D(unit_price), **kwargs,
        )

    def writeoff(self, qty, unit_price, type=Writeoff.Type.LOSS, day=date(2026, 1, 1), **kwargs):
        return Writeoff.objects.create(
            date=day, type=type, product=self.product, qty=D(qty), unit_price=D(unit_price), **kwargs,
        )
