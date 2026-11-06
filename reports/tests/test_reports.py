from datetime import date
from decimal import Decimal as D
from io import BytesIO

from django.contrib.auth.models import User
from django.test import TestCase
from openpyxl import load_workbook

from core.testing import Base
from masterdata.models import Product, Restaurant, Stall
from records.models import Purchase, Writeoff
from reports.services import reports

JAN = {"start": date(2026, 1, 1), "end": date(2026, 1, 31)}


def by(table, key):
    return {row[key]: row for row in table.rows}


class ReportTests(TestCase):
    def setUp(self):
        b = self.base = Base()
        b.purchase("10", "2", day=date(2026, 1, 1))
        b.purchase("10", "4", day=date(2026, 1, 2), pay_method="cash", pay_date=date(2026, 1, 2))
        b.sale("5", "5", day=date(2026, 1, 3))                 # 成本 15
        b.writeoff("1", "0", day=date(2026, 1, 4))             # 损耗，成本 3
        b.writeoff("2", "3", type=Writeoff.Type.RETURN, day=date(2026, 1, 5))

    def test_inventory(self):
        row, = reports.inventory_report({}).rows
        self.assertEqual((row["purchased"], row["sold"], row["written_off"], row["stock"]), (20, 5, 3, 12))
        self.assertEqual(row["avg_price"], D("3.00"))
        self.assertEqual(row["value"], D("36.00"))
        # 截止日期之前
        row, = reports.inventory_report({"as_of": date(2026, 1, 1)}).rows
        self.assertEqual(row["stock"], 10)

    def test_inventory_hide_zero(self):
        empty = Product.objects.create(supplier=self.base.supplier, name="油", unit="桶")
        self.base.purchase("1", "1", product=empty)
        self.base.sale("1", "1", product=empty)
        self.assertEqual(len(reports.inventory_report({}).rows), 2)
        self.assertEqual(len(reports.inventory_report({"hide_zero": True}).rows), 1)

    def test_purchase_report_views(self):
        self.assertEqual(reports.purchase_report(JAN, "detail").totals["amount"], D("60.00"))
        row, = reports.purchase_report(JAN, "supplier").rows
        self.assertEqual((row["count"], row["amount"]), (2, D("60.00")))
        unpaid = reports.purchase_report({**JAN, "pay_method": "unpaid"}, "detail")
        self.assertEqual(len(unpaid.rows), 1)

    def test_payables_does_not_subtract_returns(self):
        row, = reports.payables_report(JAN).rows
        self.assertEqual((row["count"], row["amount"], row["returns"]), (1, D("20.00"), D("6.00")))
        self.assertIn("pay_method__exact=unpaid", row["action"][1])

    def test_sales_with_cost_and_writeoffs(self):
        table = reports.sales_report({**JAN, "include_writeoffs": True}, "detail")
        self.assertEqual(len(table.rows), 3)
        sale = table.rows[0]
        self.assertEqual((sale["revenue"], sale["cost"], sale["profit"]), (D("25.00"), D("15.00"), D("10.00")))
        self.assertEqual(table.totals["cost"], D("15.00") + D("3.00") + D("6.00"))

        # 按档口筛选时不含冲销
        table = reports.sales_report({**JAN, "include_writeoffs": True, "stall": self.base.stall},
                                     "detail", has_location=True)
        self.assertEqual(len(table.rows), 1)

    def test_sales_grouped(self):
        row, = reports.sales_report(JAN, "product").rows
        self.assertEqual((row["count"], row["revenue"], row["rate"]), (1, D("25.00"), D("0.4")))

    def test_deleted_records_excluded(self):
        Purchase.objects.filter(date=date(2026, 1, 2)).delete()
        row, = reports.inventory_report({}).rows
        self.assertEqual(row["purchased"], 10)

    def test_location_filters(self):
        other = Stall.objects.create(restaurant=Restaurant.objects.create(
            school=self.base.school, name="二楼"), name="2号档口")
        other.suppliers.add(self.base.supplier)
        Purchase.objects.create(date=date(2026, 1, 9), stall=other, product=self.base.product,
                                qty=D(1), unit_price=D(100))
        rows = reports.purchase_report(JAN, "stall").rows
        self.assertEqual(len(rows), 2)
        table = reports.purchase_report({**JAN, "stall": other}, "detail")
        self.assertEqual(table.totals["amount"], D("100.00"))


class ReportViewTests(TestCase):
    def setUp(self):
        Base().purchase("1", "1.5", day=date.today())

    def test_pages_and_export(self):
        for name in ("inventory", "purchases", "payables", "sales"):
            self.assertEqual(self.client.get(f"/reports/{name}/").status_code, 200, name)
            response = self.client.get(f"/reports/{name}/export/")
            self.assertEqual(response.status_code, 200, name)
            self.assertIn("attachment", response["Content-Disposition"])
            load_workbook(BytesIO(response.content))

    def test_export_writes_numbers(self):
        response = self.client.get("/reports/purchases/export/", {"view": "supplier"})
        ws = load_workbook(BytesIO(response.content)).active
        values = [cell for row in ws.iter_rows(values_only=True) for cell in row]
        self.assertIn(1.5, values)  # 金额是数字，不是文本

    def test_invalid_dates(self):
        response = self.client.get("/reports/sales/", {"start": "2026-02-01", "end": "2026-01-01"})
        self.assertContains(response, "结束日期不能早于开始日期")

    def test_admin_pages(self):
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        for path in ("/admin/", "/admin/records/purchase/", "/admin/masterdata/stall/",
                     "/admin/masterdata/product/add/", "/admin/records/purchase/add/"):
            self.assertEqual(self.client.get(path).status_code, 200, path)
