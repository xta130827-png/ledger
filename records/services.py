from django.utils import timezone

from .models import Purchase, Writeoff


def entered_today(model):
    """今天录入的记录（按录入时间，不按业务日期，补录历史记录时也能看到），最新的在前。"""
    records = model.objects.filter(created_at__date=timezone.localdate()).select_related(
        "product__supplier"
    )
    if model is not Writeoff:
        records = records.select_related("stall__restaurant")
    return records.order_by("-id")


def set_payment(purchases, pay_method, pay_date):
    """批量修改付款方式和付款日期。未付款时清空付款日期。返回修改的条数。"""
    if pay_method == Purchase.PayMethod.UNPAID:
        pay_date = None
    return purchases.update(pay_method=pay_method, pay_date=pay_date, updated_at=timezone.now())


def set_invoice_type(purchases, invoice_type):
    """批量修改开票类型。返回修改的条数。"""
    return purchases.update(invoice_type=invoice_type, updated_at=timezone.now())
