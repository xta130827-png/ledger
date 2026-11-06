from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def round_money(value: Decimal) -> Decimal:
    """四舍五入到分（ROUND_HALF_UP：0.005 → 0.01，而不是银行家舍入）。"""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def compute_amount(qty: Decimal, unit_price: Decimal) -> Decimal:
    """金额 = 数量 × 单价，四舍五入到分。"""
    return round_money(qty * unit_price)
