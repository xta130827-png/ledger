"""Table → Excel（.xlsx）。数值以数字写入（不是文本），会计可以直接在 Excel 里求和、重算。"""

from decimal import Decimal
from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .tables import DATE, INT, LINK, MONEY, PERCENT, QTY, Table

NUMBER_FORMATS = {
    MONEY: "#,##0.00",
    QTY: "#,##0.###",
    INT: "#,##0",
    PERCENT: "0.0%",
    DATE: "yyyy-mm-dd",
}
BOLD = Font(bold=True)
HEADER_FILL = PatternFill("solid", fgColor="DDEBF7")
THIN = Side(style="thin", color="999999")
RED = Font(color="C00000")


def _value(value, kind):
    if kind == LINK:
        return None  # 链接只在网页上有用
    return value


def _width(value) -> int:
    """估算列宽：中文字符按 2 个宽度算。"""
    text = "" if value is None else str(value)
    return sum(2 if ord(ch) > 127 else 1 for ch in text)


def table_to_xlsx(table: Table) -> bytes:
    columns = [c for c in table.columns if c.kind != LINK]
    wb = Workbook()
    ws = wb.active
    ws.title = table.title[:31]  # Excel 工作表名最长 31 个字符

    ws.append([table.title])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"导出时间：{timezone.localtime():%Y-%m-%d %H:%M}"])
    for line in table.filters + table.notes:
        ws.append([line])
    ws.append([])

    header_row = ws.max_row + 1
    ws.append([c.label for c in columns])
    for cell in ws[header_row]:
        cell.font = BOLD
        cell.fill = HEADER_FILL
        cell.border = Border(bottom=THIN)
        cell.alignment = Alignment(horizontal="center")

    def write(row, bold=False):
        ws.append([_value(row.get(c.key), c.kind) for c in columns])
        for col, cell in zip(columns, ws[ws.max_row]):
            if col.kind in NUMBER_FORMATS:
                cell.number_format = NUMBER_FORMATS[col.kind]
            if col.numeric and isinstance(cell.value, (int, float, Decimal)) and cell.value < 0:
                cell.font = Font(bold=bold, color=RED.color)
            elif bold:
                cell.font = BOLD

    for row in table.rows:
        write(row)
    if table.totals:
        write(table.totals, bold=True)
        for cell in ws[ws.max_row]:
            cell.border = Border(top=THIN)

    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    for i, col in enumerate(columns, start=1):
        values = [col.label] + [row.get(col.key) for row in table.rows]
        width = max(_width(v) for v in values)
        if col.kind == MONEY:
            width = max(width + 3, 10)  # 千分位逗号
        ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 50)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
