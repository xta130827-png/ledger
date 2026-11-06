"""
报表的统一数据结构：网页（templates/reports/report.html）和 Excel（export.py）都从它输出，
所以页面上看到的和导出的内容一定一致。
"""

from dataclasses import dataclass, field

# 列的类型，决定显示格式和对齐方式
TEXT = "text"
DATE = "date"
INT = "int"
QTY = "qty"
MONEY = "money"
PERCENT = "percent"
LINK = "link"  # 值是 (文字, url)；Excel 里只写文字

NUMERIC = {INT, QTY, MONEY, PERCENT}


@dataclass
class Column:
    key: str
    label: str
    kind: str = TEXT

    @property
    def numeric(self) -> bool:
        return self.kind in NUMERIC


@dataclass
class Table:
    title: str
    columns: list[Column]
    rows: list[dict]
    totals: dict | None = None  # 合计行：{列 key: 值}，没有的列留空
    notes: list[str] = field(default_factory=list)  # 显示在表格上方的说明
    filters: list[str] = field(default_factory=list)  # 筛选条件的文字描述（导出 Excel 时写在表头）
