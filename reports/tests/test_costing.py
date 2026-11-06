"""移动加权平均成本（纯 Python，不需要数据库）。"""

from datetime import date
from decimal import Decimal as D
from unittest import TestCase

from reports.services.costing import Kind, Margin, Movement, compute_costs

DAY1, DAY2, DAY3 = date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)


def buy(id, day, qty, amount):
    return Movement(Kind.PURCHASE, id, day, D(qty), D(amount))


def sell(id, day, qty):
    return Movement(Kind.SALE, id, day, D(qty))


def writeoff(id, day, qty):
    return Movement(Kind.WRITEOFF, id, day, D(qty))


class CostingTests(TestCase):
    def test_weighted_average(self):
        result = compute_costs([
            buy(1, DAY1, 10, "20"),   # P = 2
            buy(2, DAY2, 10, "40"),   # Q = 20, V = 60, P = 3
            sell(1, DAY3, 5),         # 成本 15
        ])
        self.assertEqual(result.cost_of(Kind.SALE, 1), D("15.00"))
        self.assertEqual(result.qty, 15)
        self.assertEqual(result.value, D("45.00"))
        self.assertEqual(result.avg_price, 3)

    def test_selling_everything_moves_all_value_to_cost(self):
        result = compute_costs([buy(1, DAY1, 3, "10"), sell(1, DAY2, 1), sell(2, DAY2, 2)])
        self.assertEqual(result.cost_of(Kind.SALE, 1), D("3.33"))
        self.assertEqual(result.cost_of(Kind.SALE, 2), D("6.67"))  # 剩余的全部转成本
        self.assertEqual(result.qty, 0)
        self.assertEqual(result.value, 0)

    def test_restart_price_after_negative_stock(self):
        result = compute_costs([
            buy(1, DAY1, 5, "10"),    # P = 2
            sell(1, DAY2, 10),        # Q = -5, V = -10
            buy(2, DAY3, 6, "6"),     # 以本次进价 1 重新开始，而不是 P = -4
        ])
        self.assertEqual(result.cost_of(Kind.SALE, 1), D("20.00"))
        self.assertEqual(result.avg_price, 1)
        self.assertEqual(result.qty, 1)
        self.assertEqual(result.value, D("1.00"))

    def test_same_day_purchase_before_sale(self):
        # 销售的 id 更小，但同一天里进货排在前面
        result = compute_costs([sell(1, DAY1, 10), buy(2, DAY1, 10, "10")])
        self.assertEqual(result.cost_of(Kind.SALE, 1), D("10.00"))
        self.assertEqual(result.qty, 0)

    def test_cost_never_drives_value_negative_while_stock_positive(self):
        # P = 0.005，每次舍入成 0.01，不加限制的话第三次会把 V 扣成负数
        result = compute_costs([buy(1, DAY1, 4, "0.02")] + [sell(i, DAY2, 1) for i in (1, 2, 3, 4)])
        costs = [result.cost_of(Kind.SALE, i) for i in (1, 2, 3, 4)]
        self.assertEqual(costs, [D("0.01"), D("0.01"), D("0.00"), D("0.00")])
        self.assertEqual(result.value, 0)

    def test_negative_writeoff_adds_stock_at_average_price(self):
        result = compute_costs([buy(1, DAY1, 10, "20"), writeoff(1, DAY2, -2)])
        self.assertEqual(result.cost_of(Kind.WRITEOFF, 1), D("-4.00"))
        self.assertEqual(result.qty, 12)
        self.assertEqual(result.value, D("24.00"))

    def test_margin(self):
        self.assertEqual(Margin(D(100), D(75)).profit, 25)
        self.assertEqual(Margin(D(100), D(75)).rate, D("0.25"))
        self.assertIsNone(Margin(D(0), D(5)).rate)
