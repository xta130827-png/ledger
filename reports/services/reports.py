"""
把查询结果组装成 Table（网页和 Excel 共用）。

每个函数的参数 f 是筛选表单的 cleaned_data，view 是汇总方式。
"""

from collections import defaultdict
from decimal import Decimal
from urllib.parse import urlencode

from django.urls import reverse

from core.money import round_money
from records.models import Purchase

from ..tables import DATE, INT, LINK, MONEY, PERCENT, QTY, Column, Table
from . import queries
from .costing import Kind, Margin

ZERO = Decimal(0)
REFERENCE_NOTE = "成本、毛利按移动加权平均计算，仅供参考；正式毛利以会计核算为准。"


def _sum(rows, key):
    return sum((row[key] for row in rows if row.get(key) is not None), ZERO)


def _place(stall):
    return f"{stall.restaurant.school.name} {stall.restaurant.name} {stall.name}"


# ---- 板块 1：库存 ----

def inventory_report(f) -> Table:
    rows = []
    for item in queries.inventory(as_of=f.get("as_of"), supplier=f.get("supplier")):
        product, cost = item["product"], item["cost"]
        stock = item["purchased"] - item["sold"] - item["written_off"]
        if f.get("hide_zero") and stock == 0:
            continue
        rows.append({
            "supplier": product.supplier.short_name,
            "product": str(product),
            "inactive": "" if product.active else "已停用",
            "purchased": item["purchased"],
            "sold": item["sold"],
            "written_off": item["written_off"],
            "stock": stock,
            "avg_price": round_money(cost.avg_price),
            "value": round_money(cost.value),
        })
    return Table(
        title="库存",
        columns=[
            Column("supplier", "供应商"),
            Column("product", "产品"),
            Column("inactive", "状态"),
            Column("purchased", "进货数量", QTY),
            Column("sold", "销售数量", QTY),
            Column("written_off", "冲销数量", QTY),
            Column("stock", "库存", QTY),
            Column("avg_price", "平均进价（参考）", MONEY),
            Column("value", "库存金额（参考）", MONEY),
        ],
        rows=rows,
        totals={"supplier": "合计", "value": _sum(rows, "value")},
        notes=["库存 = 进货 − 销售 − 冲销。负数（标红）说明有出库没有对应的进货，请检查是否漏录。",
               "平均进价、库存金额按移动加权平均计算，仅供参考。"],
    )


# ---- 板块 2：进货统计 ----

def purchase_report(f, view) -> Table:
    qs = queries.purchases(f)
    if view == "supplier":
        rows = [
            {"supplier": r["product__supplier__short_name"], "count": r["count"], "amount": r["amount"]}
            for r in queries.summarize(qs, "product__supplier__short_name")
        ]
        columns = [Column("supplier", "供应商"), Column("count", "笔数", INT),
                   Column("amount", "金额", MONEY)]
        first = "supplier"
    elif view == "stall":
        rows = [
            {"school": r["stall__restaurant__school__name"],
             "restaurant": r["stall__restaurant__name"],
             "stall": r["stall__name"], "count": r["count"], "amount": r["amount"]}
            for r in queries.summarize(
                qs, "stall__restaurant__school__name", "stall__restaurant__name", "stall__name"
            )
        ]
        columns = [Column("school", "学校"), Column("restaurant", "餐厅"), Column("stall", "档口"),
                   Column("count", "笔数", INT), Column("amount", "金额", MONEY)]
        first = "school"
    else:
        rows = [
            {"date": p.date, "place": _place(p.stall), "supplier": p.product.supplier.short_name,
             "product": str(p.product), "qty": p.qty, "unit_price": p.unit_price, "amount": p.amount,
             "pay_method": p.get_pay_method_display(), "pay_date": p.pay_date,
             "invoice_type": p.get_invoice_type_display(), "note": p.note}
            for p in qs
        ]
        columns = [
            Column("date", "日期", DATE), Column("place", "档口"), Column("supplier", "供应商"),
            Column("product", "产品"), Column("qty", "数量", QTY), Column("unit_price", "单价", MONEY),
            Column("amount", "金额", MONEY), Column("pay_method", "付款方式"),
            Column("pay_date", "付款日期", DATE), Column("invoice_type", "开票类型"),
            Column("note", "备注"),
        ]
        first = "date"

    count = sum(r["count"] for r in rows) if view in ("supplier", "stall") else len(rows)
    totals = {first: "合计", "amount": _sum(rows, "amount")}
    if view in ("supplier", "stall"):
        totals["count"] = count
    return Table(title="进货统计", columns=columns, rows=rows, totals=totals,
                 notes=[f"共 {count} 笔进货。"])


# ---- 应付汇总 ----

def payables_report(f) -> Table:
    changelist = reverse("admin:records_purchase_changelist")
    rows = []
    for r in queries.payables(f):
        link = None
        if r["count"]:
            params = urlencode({"pay_method__exact": Purchase.PayMethod.UNPAID,
                                "product__supplier__id__exact": r["supplier_id"]})
            link = ("去付款", f"{changelist}?{params}")
        rows.append({"supplier": r["supplier"], "count": r["count"], "amount": r["amount"],
                     "returns": r["returns"], "action": link})
    return Table(
        title="应付汇总",
        columns=[Column("supplier", "供应商"), Column("count", "未付笔数", INT),
                 Column("amount", "未付金额", MONEY), Column("returns", "同期退货冲销（参考）", MONEY),
                 Column("action", "", LINK)],
        rows=rows,
        totals={"supplier": "合计", "count": sum(r["count"] for r in rows),
                "amount": _sum(rows, "amount"), "returns": _sum(rows, "returns")},
        notes=["日期范围按进货日期筛选。退货冲销金额只作参考，没有从应付金额中扣除。",
               "点“去付款”打开该供应商的未付款进货列表，可以勾选后批量修改付款状态。"],
    )


# ---- 板块 3：销售统计 ----

def _sale_rows(f, include_writeoffs):
    """销售（和冲销）的明细行，每行带上成本。"""
    sales = list(queries.sales(f))
    writeoffs = list(queries.writeoffs(f)) if include_writeoffs else []
    product_ids = {r.product_id for r in sales} | {r.product_id for r in writeoffs}
    costs = queries.product_costs(product_ids)

    rows = []
    for kind, records in ((Kind.SALE, sales), (Kind.WRITEOFF, writeoffs)):
        for r in records:
            cost = costs[r.product_id].cost_of(kind, r.pk)
            margin = Margin(r.amount, cost)
            rows.append({
                "date": r.date,
                "place": _place(r.stall) if kind is Kind.SALE else f"（冲销·{r.get_type_display()}）",
                "supplier": r.product.supplier.short_name,
                "product": str(r.product),
                "qty": r.qty,
                "unit_price": r.unit_price,
                "revenue": r.amount,
                "cost": cost,
                "profit": margin.profit,
                "rate": margin.rate,
                "note": r.note,
                "_sort": (r.date, kind is Kind.WRITEOFF, r.pk),
                "is_writeoff": kind is Kind.WRITEOFF,
            })
    rows.sort(key=lambda row: row["_sort"])
    return rows


def _group(rows, key):
    groups = defaultdict(lambda: {"count": 0, "revenue": ZERO, "cost": ZERO})
    for row in rows:
        g = groups[row[key]]
        g["count"] += 1
        g["revenue"] += row["revenue"]
        g["cost"] += row["cost"]
    result = []
    # 冲销行（"（冲销·…）"）排在最后
    for name in sorted(groups, key=lambda n: (n.startswith("（冲销"), n)):
        g = groups[name]
        margin = Margin(g["revenue"], g["cost"])
        result.append({key: name, "count": g["count"], "revenue": g["revenue"], "cost": g["cost"],
                       "profit": margin.profit, "rate": margin.rate})
    return result


def sales_report(f, view, has_location=False) -> Table:
    # 冲销不属于任何档口，按学校 / 餐厅 / 档口筛选时不包含
    include_writeoffs = f.get("include_writeoffs") and not has_location
    detail = _sale_rows(f, include_writeoffs)
    money_columns = [
        Column("revenue", "销售额", MONEY), Column("cost", "成本（参考）", MONEY),
        Column("profit", "毛利（参考）", MONEY), Column("rate", "毛利率（参考）", PERCENT),
    ]
    if view in ("stall", "supplier", "product"):
        key, label = {"stall": ("place", "档口"), "supplier": ("supplier", "供应商"),
                      "product": ("product", "产品")}[view]
        rows = _group(detail, key)
        columns = [Column(key, label), Column("count", "笔数", INT), *money_columns]
    else:
        key = "date"
        rows = detail
        columns = [Column("date", "日期", DATE), Column("place", "档口"), Column("supplier", "供应商"),
                   Column("product", "产品"), Column("qty", "数量", QTY),
                   Column("unit_price", "单价", MONEY), *money_columns, Column("note", "备注")]

    total = Margin(_sum(detail, "revenue"), _sum(detail, "cost"))
    totals = {key: "合计", "revenue": total.revenue, "cost": total.cost,
              "profit": total.profit, "rate": total.rate}
    if view != "detail":
        totals["count"] = len(detail)

    notes = [REFERENCE_NOTE]
    if f.get("include_writeoffs"):
        notes.append("冲销的“销售额”是冲销金额：原价退货毛利约为 0，损耗（单价 0）的毛利为负的成本。")
        if has_location:
            notes.append("按学校 / 餐厅 / 档口筛选时，冲销不属于任何档口，所以不包含在内。")
    return Table(title="销售统计", columns=columns, rows=rows, totals=totals, notes=notes)
