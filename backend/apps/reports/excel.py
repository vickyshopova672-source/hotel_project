"""A report as an Excel file: one sheet for every table."""

import re
from io import BytesIO

from django.utils.formats import date_format
from openpyxl import Workbook
from openpyxl.cell import Cell as ExcelCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from .registry import PeriodKind, Report
from .table import Cell, ColumnType, Query, Table

FORMATS = {
    ColumnType.DATE: "dd.mm.yyyy",
    ColumnType.MONEY: "#,##0.00",
    ColumnType.PERCENT: "0.0%",
}
BOLD = Font(bold=True)
MAX_WIDTH = 60


def _describe(report: Report, query: Query) -> str:
    """The hotel or the company, and the period."""
    parts = [str(query.hotel or query.company)]
    if report.period != PeriodKind.NONE:
        days = dict.fromkeys((query.start, query.end))
        parts.append(" – ".join(date_format(day, "d.m.Y") for day in days))
    return ", ".join(parts)


def _write(cell: ExcelCell, value: Cell, type_: str = ColumnType.TEXT) -> None:
    if value is None or value == "":
        return
    if isinstance(value, str):
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
        cell.data_type = "s"  # a name that starts with "=" must not become a formula
        return
    cell.value = value / 100 if type_ == ColumnType.PERCENT else value
    if type_ in FORMATS:
        cell.number_format = FORMATS[type_]


def _fill(sheet, heading: list[str], table: Table) -> None:
    for row, line in enumerate(heading, start=1):
        _write(sheet.cell(row, 1), line)
    sheet["A1"].font = BOLD
    row = len(heading) + 2
    for index, column in enumerate(table.columns, start=1):
        cell = sheet.cell(row, index)
        _write(cell, column.title)
        cell.font, cell.alignment = BOLD, Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = sheet.cell(row + 1, 1)

    lines = [item.cells for item in table.rows]
    if table.total is not None:
        lines.append(table.total)
    for cells in lines:
        row += 1
        for index, (value, column) in enumerate(zip(cells, table.columns, strict=True), start=1):
            _write(sheet.cell(row, index), value, column.type)
            if cells is table.total:
                sheet.cell(row, index).font = BOLD
    for index, column in enumerate(table.columns):
        longest = max((len(str(cells[index] or "")) for cells in lines), default=0)
        width = min(max(longest, len(column.title) // 2, 10) + 3, MAX_WIDTH)
        sheet.column_dimensions[get_column_letter(index + 1)].width = width


def to_excel(report: Report, query: Query, tables: list[Table]) -> bytes:
    book = Workbook()
    book.remove(book.active)
    for table in tables:
        # Excel allows 31 characters, without these signs.
        sheet = book.create_sheet(re.sub(r"[\\/*?:\[\]]", " ", table.title)[:31])
        heading = [f"{report.title}: {table.title}", _describe(report, query)]
        _fill(sheet, heading + ([table.note] if table.note else []), table)
    output = BytesIO()
    book.save(output)
    return output.getvalue()
