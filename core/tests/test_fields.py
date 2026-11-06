from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from core.fields import MoneyField, QuantityField
from core.money import compute_amount, round_money


class FieldTests(SimpleTestCase):
    def test_money_stored_as_cents(self):
        field = MoneyField()
        self.assertEqual(field.get_prep_value(D("12.5")), 1250)
        self.assertEqual(field.from_db_value(1250, None, None), D("12.50"))

    def test_quantity_stored_as_thousandths(self):
        field = QuantityField()
        self.assertEqual(field.get_prep_value("2.5"), 2500)
        self.assertEqual(str(field.from_db_value(2500, None, None)), "2.5")
        self.assertEqual(str(field.from_db_value(10000, None, None)), "10")

    def test_rejects_float_and_bool(self):
        with self.assertRaises(TypeError):
            MoneyField().to_python(0.1)
        with self.assertRaises(TypeError):
            MoneyField().to_python(True)

    def test_too_many_decimal_places_is_an_error_not_rounded(self):
        with self.assertRaises(ValidationError):
            MoneyField().to_python("1.234")
        with self.assertRaises(ValidationError):
            QuantityField().to_python("1.2345")

    def test_invalid_numbers(self):
        for value in ("abc", "NaN", "Infinity"):
            with self.assertRaises(ValidationError):
                MoneyField().to_python(value)

    def test_empty_is_none(self):
        self.assertIsNone(MoneyField().to_python(""))
        self.assertIsNone(MoneyField().get_prep_value(None))


class MoneyTests(SimpleTestCase):
    def test_round_half_up(self):
        self.assertEqual(round_money(D("0.005")), D("0.01"))
        self.assertEqual(round_money(D("0.015")), D("0.02"))  # 不是银行家舍入
        self.assertEqual(compute_amount(D("2.5"), D("3.33")), D("8.33"))
