"""
下拉框的可选项：录入页、htmx 联动接口、Admin 共用。

录入页的联动：餐厅 → 档口 → 供应商（档口的指定供应商）→ 产品，只列出启用的。
Admin 修改历史记录时要能选到已停用的资料，所以用分组的完整列表，停用的加标记。
"""

from itertools import groupby

from .models import Product, Restaurant, Stall, Supplier


def _id(value) -> int | None:
    """把请求里的 id 转成 int；不是正整数就当作没选。"""
    value = getattr(value, "pk", value)
    try:
        value = int(value)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


# ---- 录入页联动（只列启用的） ----

def active_restaurants():
    return Restaurant.objects.filter(active=True, school__active=True).select_related("school")


def stalls_of(restaurant_id):
    restaurant_id = _id(restaurant_id)
    if restaurant_id is None:
        return Stall.objects.none()
    return Stall.objects.filter(restaurant_id=restaurant_id, active=True)


def suppliers_of(stall_id):
    """档口的指定供应商。"""
    stall_id = _id(stall_id)
    if stall_id is None:
        return Supplier.objects.none()
    return Supplier.objects.filter(stalls=stall_id, active=True)


def active_suppliers():
    return Supplier.objects.filter(active=True)


def products_of(supplier_id):
    supplier_id = _id(supplier_id)
    if supplier_id is None:
        return Product.objects.none()
    return Product.objects.filter(supplier_id=supplier_id, active=True)


# ---- 分组的下拉选项（渲染成 <optgroup>） ----

def _label(obj, text):
    return text if obj.active else f"{text}（已停用）"


def _grouped(objects, group_key, label):
    return [
        (group_label, [(obj.pk, label(obj)) for obj in items])
        for group_label, items in groupby(objects, key=group_key)
    ]


def restaurant_choices(queryset=None):
    """餐厅按学校分组（不同学校可能都有"一楼"）。"""
    queryset = Restaurant.objects.all() if queryset is None else queryset
    restaurants = queryset.select_related("school").order_by("school__name", "name")
    return _grouped(restaurants, lambda r: r.school.name, lambda r: _label(r, r.name))


def stall_choices():
    """档口按"学校 餐厅"分组。"""
    stalls = Stall.objects.select_related("restaurant__school").order_by(
        "restaurant__school__name", "restaurant__name", "name"
    )
    return _grouped(
        stalls,
        lambda s: f"{s.restaurant.school.name} {s.restaurant.name}",
        lambda s: _label(s, s.name),
    )


def product_choices():
    """产品按供应商分组。"""
    products = Product.objects.select_related("supplier").order_by(
        "supplier__short_name", "name", "spec"
    )
    return _grouped(products, lambda p: p.supplier.short_name, lambda p: _label(p, str(p)))
