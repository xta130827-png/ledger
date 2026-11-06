"""
移动加权平均成本（纯 Python，不依赖 Django，方便单元测试）。

成本不入库：每次查询时，把一个产品的全部记录按时间顺序重新算一遍。
这样修改、删除或补录历史记录后，结果自动正确。

排序：按日期；同一天内先进货、后出库；再按 id。

状态：库存数量 Q，库存金额 V（始终是整分），平均价 P（不舍入）

  进货 q 件，金额 a：
    进货前 Q > 0     → Q += q; V += a; P = V / Q                   正常加权
    进货前 Q ≤ 0     → P = a / q; V = round(a + Q × P); Q += q     以本次进价重新开始（见下方说明）

  出库 q 件（销售、冲销；负数冲销就是 q < 0 的入库，用同一公式）：
    出库后 Q = 0     → c = V                    把剩余金额全部转成本，不留残差
    出库后 Q > 0     → c = min(round(P × q), V)  成本不超过剩余金额，保证 Q > 0 时 V ≥ 0
    出库后 Q < 0     → c = round(P × q)
    Q -= q; V -= c

  任何一步之后 Q = 0 → V = 0

为什么进货前 Q ≤ 0 时要重新开始：
  库存为负说明有出库没对应的进货（漏录或晚录），那些出库是按旧的 P 计的成本，金额 V 也是负的。
  如果照常 P = V / Q，P 会被扭曲，甚至变成负数。例如：
    P = 2 时卖出 5 件 → Q = -5, V = -10；再进货 6 件共 6 元 → Q = 1, V = -4, P = -4（负成本！）
  所以这时直接用本次进价作为新的 P。
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum

from core.money import round_money

ZERO = Decimal(0)


class Kind(Enum):
    PURCHASE = "purchase"
    SALE = "sale"
    WRITEOFF = "writeoff"


@dataclass(frozen=True)
class Movement:
    """一笔库存变动。amount 是记录的金额（进货时是进货金额；出库时算成本用不到）。"""

    kind: Kind
    id: int
    date: date
    qty: Decimal
    amount: Decimal = ZERO
    product_id: int | None = None

    @property
    def key(self) -> tuple[Kind, int]:
        """不同表的 id 会重复，所以用 (类型, id) 唯一标识一笔记录。"""
        return self.kind, self.id


def sort_key(m: Movement):
    # 同一天：先进货（0）后出库（1）；再按 id；最后按类型，保证结果稳定
    return m.date, 0 if m.kind is Kind.PURCHASE else 1, m.id, m.kind.value


@dataclass
class CostResult:
    """一个产品的计算结果。"""

    costs: dict[tuple[Kind, int], Decimal] = field(default_factory=dict)  # 每笔出库的成本
    qty: Decimal = ZERO  # 期末库存数量
    value: Decimal = ZERO  # 期末库存金额（未舍入）
    avg_price: Decimal = ZERO  # 期末平均价（未舍入）

    def cost_of(self, kind: Kind, id: int) -> Decimal:
        return self.costs[(kind, id)]


def compute_costs(movements: Iterable[Movement]) -> CostResult:
    """一个产品的全部记录 → 每笔出库的成本 + 期末库存。"""
    result = CostResult()
    q, v, p = ZERO, ZERO, ZERO

    for m in sorted(movements, key=sort_key):
        if m.kind is Kind.PURCHASE:
            if q > 0:
                q += m.qty
                v += m.amount
                p = v / q
            else:
                # 写成 a + 旧Q × P 而不是 新Q × P：旧 Q = 0 时 V 正好等于 a，不会因除法产生 0.999…
                p = m.amount / m.qty
                v = round_money(m.amount + q * p)
                q += m.qty
        else:
            remaining = q - m.qty
            if remaining == 0:
                cost = v
            else:
                cost = round_money(p * m.qty)
                if m.qty > 0 and remaining > 0:
                    # 每次舍入可能多扣 0.005，小金额时累计起来会把 V 扣成负数（库存却还是正的）
                    cost = min(cost, v)
            q = remaining
            v -= cost
            result.costs[m.key] = cost

        if q == 0:
            v = ZERO

    result.qty, result.value, result.avg_price = q, v, p
    return result


def compute_costs_by_product(movements: Iterable[Movement]) -> dict[int, CostResult]:
    """多个产品的记录混在一起 → 按 product_id 分开计算。"""
    by_product: dict[int, list[Movement]] = defaultdict(list)
    for m in movements:
        by_product[m.product_id].append(m)
    return {pid: compute_costs(ms) for pid, ms in by_product.items()}


@dataclass(frozen=True)
class Margin:
    revenue: Decimal
    cost: Decimal

    @property
    def profit(self) -> Decimal:
        return self.revenue - self.cost

    @property
    def rate(self) -> Decimal | None:
        """毛利率（0.25 表示 25%）。销售额为 0 时没有意义，返回 None。"""
        if self.revenue == 0:
            return None
        return self.profit / self.revenue
