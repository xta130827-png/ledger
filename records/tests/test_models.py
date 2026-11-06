from datetime import date
from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from core.testing import Base
from records.models import Purchase, Sale, Writeoff


class RecordModelTests(TestCase):
    def setUp(self):
        self.base = Base()

    def test_amount_computed_and_rounded_half_up(self):
        p = self.base.purchase("2.5", "3.33")
        p.refresh_from_db()
        self.assertEqual(p.amount, D("8.33"))
        self.assertEqual(p.supplier, self.base.supplier)

    def test_amount_updated_with_update_fields(self):
        p = self.base.purchase("2", "3")
        p.qty = D("5")
        p.save(update_fields=["qty"])
        p.refresh_from_db()
        self.assertEqual(p.amount, D("15.00"))

    def test_soft_delete_instance_and_queryset(self):
        p1 = self.base.purchase("1", "1")
        self.base.purchase("1", "1")
        p1.delete()
        self.assertEqual(Purchase.objects.count(), 1)
        Purchase.objects.all().delete()
        self.assertEqual(Purchase.objects.count(), 0)
        self.assertEqual(Purchase.all_objects.count(), 2)
        self.assertTrue(self.base.product.is_referenced())

    def test_unpaid_must_not_have_pay_date(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.base.purchase("1", "1", pay_method=Purchase.PayMethod.UNPAID, pay_date=date(2026, 1, 2))
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.base.purchase("1", "1", pay_method=Purchase.PayMethod.WECHAT)

    def test_purchase_clean(self):
        p = Purchase(date=date(2026, 1, 1), stall=self.base.stall, product=self.base.product,
                     qty=D(1), unit_price=D(1), pay_method=Purchase.PayMethod.UNPAID,
                     pay_date=date(2026, 1, 2))
        p.full_clean()
        self.assertIsNone(p.pay_date)  # 未付款时自动清空
        p.pay_method = Purchase.PayMethod.CASH
        with self.assertRaises(ValidationError):
            p.full_clean()

    def test_qty_and_price_constraints(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.base.sale("0", "1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.base.sale("1", "-1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.base.writeoff("0", "1")
        self.base.writeoff("-1", "1", note="盘盈")  # 冲销数量可以是负数

    def test_writeoff_needs_note_when_other_or_negative(self):
        for type, qty in ((Writeoff.Type.OTHER, D(1)), (Writeoff.Type.LOSS, D(-1))):
            w = Writeoff(date=date(2026, 1, 1), type=type, product=self.base.product,
                         qty=qty, unit_price=D(1))
            with self.assertRaises(ValidationError):
                w.full_clean()
            w.note = "说明"
            w.full_clean()

    def test_sale_rejects_zero_qty_in_clean(self):
        s = Sale(date=date(2026, 1, 1), stall=self.base.stall, product=self.base.product,
                 qty=D(0), unit_price=D(1))
        with self.assertRaises(ValidationError):
            s.full_clean()
