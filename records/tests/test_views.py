from datetime import date
from decimal import Decimal as D
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.test import TestCase

from core.testing import Base
from masterdata.models import Product, Stall, Supplier
from records.models import Purchase, Sale, Writeoff


class EntryViewTests(TestCase):
    def setUp(self):
        self.base = Base()

    def purchase_data(self, **overrides):
        b = self.base
        return {
            "date": "2026-01-05", "restaurant": b.restaurant.pk, "stall": b.stall.pk,
            "supplier": b.supplier.pk, "product": b.product.pk, "qty": "2.5", "unit_price": "3.33",
            "pay_method": "unpaid", "pay_date": "", "invoice_type": "none", "note": "", **overrides,
        }

    def test_pages_render(self):
        for url in ("/", "/entry/purchase/", "/entry/sale/", "/entry/writeoff/"):
            self.assertEqual(self.client.get(url, follow=True).status_code, 200, url)

    def test_purchase_entry_saves_and_keeps_fields(self):
        response = self.client.post("/entry/purchase/", self.purchase_data())
        self.assertEqual(response.status_code, 302)
        p = Purchase.objects.get()
        self.assertEqual(p.amount, D("8.33"))
        params = parse_qs(urlparse(response["Location"]).query)
        self.assertEqual(params["date"], ["2026-01-05"])
        self.assertEqual(params["stall"], [str(self.base.stall.pk)])
        self.assertEqual(params["supplier"], [str(self.base.supplier.pk)])
        # 今天录入的记录列在页面下方
        self.assertContains(self.client.get(response["Location"]), "大米")

    def test_cannot_pick_product_of_non_designated_supplier(self):
        other = Supplier.objects.create(short_name="供应商B")
        product = Product.objects.create(supplier=other, name="面粉", unit="袋")
        response = self.client.post("/entry/purchase/", self.purchase_data(
            supplier=other.pk, product=product.pk))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Purchase.objects.count(), 0)

    def test_inactive_stall_not_selectable(self):
        self.base.stall.active = False
        self.base.stall.save()
        self.client.post("/entry/sale/", self.purchase_data())
        self.assertEqual(Sale.objects.count(), 0)

    def test_writeoff_entry(self):
        b = self.base
        response = self.client.post("/entry/writeoff/", {
            "date": "2026-01-05", "type": "loss", "supplier": b.supplier.pk, "product": b.product.pk,
            "qty": "1", "unit_price": "0", "note": "",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Writeoff.objects.count(), 1)


class HtmxTests(TestCase):
    def setUp(self):
        self.base = Base()

    def test_chained_options_only_active(self):
        b = self.base
        Stall.objects.create(restaurant=b.restaurant, name="停用档口", active=False)
        html = self.client.get("/htmx/stalls/", {"restaurant": b.restaurant.pk}).content.decode()
        self.assertIn("1号档口", html)
        self.assertNotIn("停用档口", html)
        html = self.client.get("/htmx/suppliers/", {"stall": b.stall.pk}).content.decode()
        self.assertIn("供应商A", html)
        html = self.client.get("/htmx/products/", {"supplier": b.supplier.pk}).content.decode()
        self.assertIn("大米", html)
        self.assertEqual(self.client.get("/htmx/stalls/", {"restaurant": "abc"}).status_code, 200)

    def test_amount_preview(self):
        self.assertEqual(self.client.get("/htmx/amount/", {"qty": "2.5", "unit_price": "3.33"}).content, b"8.33")
        self.assertEqual(self.client.get("/htmx/amount/", {"qty": "x", "unit_price": "1"}).content.decode(), "—")
        self.assertEqual(self.client.get("/htmx/amount/", {"qty": "1.2345", "unit_price": "1"}).content.decode(), "—")


class BulkPaymentTests(TestCase):
    def setUp(self):
        self.base = Base()
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        self.records = [self.base.purchase("1", "10"), self.base.purchase("2", "10")]

    def post(self, action, **data):
        return self.client.post("/admin/records/purchase/", {
            "action": action, "_selected_action": [r.pk for r in self.records], **data,
        })

    def test_confirmation_page_then_apply(self):
        response = self.post("set_payment")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "30.00")  # 金额合计
        self.assertFalse(Purchase.objects.exclude(pay_method="unpaid").exists())

        self.post("set_payment", apply="1", pay_method="wechat", pay_date="2026-02-01")
        self.assertEqual(set(Purchase.objects.values_list("pay_method", "pay_date")),
                         {("wechat", date(2026, 2, 1))})

        self.post("set_payment", apply="1", pay_method="unpaid", pay_date="2026-02-01")
        self.assertEqual(set(Purchase.objects.values_list("pay_method", "pay_date")), {("unpaid", None)})

    def test_paid_requires_date(self):
        self.post("set_payment", apply="1", pay_method="cash", pay_date="")
        self.assertFalse(Purchase.objects.exclude(pay_method="unpaid").exists())

    def test_set_invoice_type(self):
        self.post("set_invoice_type", apply="1", invoice_type="special")
        self.assertEqual(set(Purchase.objects.values_list("invoice_type", flat=True)), {"special"})
