import datetime
from decimal import Decimal

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from reports.tables import DATE, LINK, MONEY, PERCENT, QTY

register = template.Library()


def format_value(value, kind) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, (Decimal, int)) and not isinstance(value, bool):
        if kind == MONEY:
            return f"{value:,.2f}"
        if kind == QTY:
            return f"{value:,f}"
        if kind == PERCENT:
            return f"{value * 100:.1f}%"
    if kind == DATE and isinstance(value, datetime.date):
        return value.isoformat()
    # 其他情况（文字，或合计行里放在数字列的"合计"字样）原样显示
    return str(value)


def _is_negative(value) -> bool:
    return isinstance(value, (Decimal, int)) and not isinstance(value, bool) and value < 0


@register.simple_tag
def cell(row, column):
    """一个单元格：数字右对齐，负数标红。"""
    value = row.get(column.key)
    if column.kind == LINK:
        if not value:
            return mark_safe("<td></td>")
        text, url = value
        return format_html('<td><a href="{}">{}</a></td>', url, text)
    classes = []
    if column.numeric:
        classes.append("text-end text-nowrap")
        if _is_negative(value):
            classes.append("negative")
    return format_html('<td class="{}">{}</td>', " ".join(classes), format_value(value, column.kind))
