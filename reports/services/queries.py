"""
统计用的数据库查询。只负责"取数"，组装成报表在 reports.py，成本计算在 costing.py。

筛选条件 f 是筛选表单的 cleaned_data（dict），没填的条件为 None / ""。
"""

from django.db.models import Count, Sum

from masterdata.models import Product
from records.models import Purchase, Sale, Writeoff

from .costing import CostResult, Kind, Movement, compute_costs_by_product

MODELS = [(Kind.PURCHASE, Purchase), (Kind.SALE, Sale), (Kind.WRITEOFF, Writeoff)]


# ---- 成本计算的输入 ----

def load_movements(product_ids=None, as_of=None) -> list[Movement]:
    """三种记录（不含已删除的）→ Movement 列表。

    product_ids 为 None 时读取全部产品；as_of 不为空时只取这一天及以前的记录。
    """
    movements = []
    for kind, model in MODELS:
        rows = model.objects.all()
        if product_ids is not None:
            rows = rows.filter(product_id__in=product_ids)
        if as_of:
            rows = rows.filter(date__lte=as_of)
        for id, date, qty, amount, product_id in rows.values_list(
            "id", "date", "qty", "amount", "product_id"
        ):
            movements.append(Movement(kind, id, date, qty, amount, product_id))
    return movements


def product_costs(product_ids=None, as_of=None) -> dict[int, CostResult]:
    """每个产品的成本计算结果。

    注意：即使报表只看某一段日期，也必须从头计算全部历史，
    因为某天的平均价取决于之前所有的进货和出库。筛选日期在拿到结果之后再做。
    """
    return compute_costs_by_product(load_movements(product_ids, as_of))


# ---- 通用筛选 ----

def filter_dates(qs, f):
    if f.get("start"):
        qs = qs.filter(date__gte=f["start"])
    if f.get("end"):
        qs = qs.filter(date__lte=f["end"])
    return qs


def filter_location(qs, f):
    if f.get("school"):
        qs = qs.filter(stall__restaurant__school=f["school"])
    if f.get("restaurant"):
        qs = qs.filter(stall__restaurant=f["restaurant"])
    if f.get("stall"):
        qs = qs.filter(stall=f["stall"])
    return qs


def filter_supplier(qs, f):
    if f.get("supplier"):
        qs = qs.filter(product__supplier=f["supplier"])
    return qs


def summarize(qs, *group_by):
    """按 group_by 分组，统计笔数和金额合计。"""
    return list(
        qs.values(*group_by).annotate(count=Count("id"), amount=Sum("amount")).order_by(*group_by)
    )


# ---- 库存 ----

def inventory(as_of=None, supplier=None) -> list[dict]:
    """每个产品的进货 / 销售 / 冲销数量合计和成本计算结果（只列有记录的产品）。"""

    def qty_by_product(model):
        qs = model.objects.all()
        if as_of:
            qs = qs.filter(date__lte=as_of)
        if supplier:
            qs = qs.filter(product__supplier=supplier)
        return dict(qs.values("product").annotate(total=Sum("qty")).values_list("product", "total"))

    purchased, sold, written_off = (qty_by_product(m) for m in (Purchase, Sale, Writeoff))
    product_ids = set(purchased) | set(sold) | set(written_off)
    costs = product_costs(product_ids, as_of)
    products = Product.objects.filter(pk__in=product_ids).select_related("supplier")

    rows = []
    for product in products:
        result = costs[product.pk]
        rows.append({
            "product": product,
            "purchased": purchased.get(product.pk, 0),
            "sold": sold.get(product.pk, 0),
            "written_off": written_off.get(product.pk, 0),
            "cost": result,
        })
    return rows


# ---- 进货 ----

def purchases(f):
    qs = Purchase.objects.select_related("stall__restaurant__school", "product__supplier")
    qs = filter_supplier(filter_location(filter_dates(qs, f), f), f)
    if f.get("pay_method"):
        qs = qs.filter(pay_method=f["pay_method"])
    if f.get("invoice_type"):
        qs = qs.filter(invoice_type=f["invoice_type"])
    return qs.order_by("date", "id")


# ---- 应付 ----

def payables(f) -> list[dict]:
    """按供应商：未付款的笔数和金额；同期退货冲销的金额（只作参考，不从应付里扣）。"""
    unpaid = filter_supplier(filter_dates(Purchase.objects.filter(pay_method=Purchase.PayMethod.UNPAID), f), f)
    returns = filter_supplier(filter_dates(Writeoff.objects.filter(type=Writeoff.Type.RETURN), f), f)

    by_supplier = {}
    for row in summarize(unpaid, "product__supplier", "product__supplier__short_name"):
        by_supplier[row["product__supplier"]] = {
            "supplier_id": row["product__supplier"],
            "supplier": row["product__supplier__short_name"],
            "count": row["count"],
            "amount": row["amount"],
            "returns": None,
        }
    for row in summarize(returns, "product__supplier", "product__supplier__short_name"):
        entry = by_supplier.setdefault(row["product__supplier"], {
            "supplier_id": row["product__supplier"],
            "supplier": row["product__supplier__short_name"],
            "count": 0,
            "amount": None,
            "returns": None,
        })
        entry["returns"] = row["amount"]
    return sorted(by_supplier.values(), key=lambda r: r["supplier"])


# ---- 销售 ----

def sales(f):
    qs = Sale.objects.select_related("stall__restaurant__school", "product__supplier")
    return filter_supplier(filter_location(filter_dates(qs, f), f), f)


def writeoffs(f):
    qs = Writeoff.objects.select_related("product__supplier")
    return filter_supplier(filter_dates(qs, f), f)
