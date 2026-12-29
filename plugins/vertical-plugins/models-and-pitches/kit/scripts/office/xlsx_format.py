"""Institutional workbook formatting (spec 073 FR-021–FR-029, FR-050–FR-053).

Number formats follow the banker convention: thousands separators, one decimal for
currency in millions, parentheses for negatives, a dash for zero, and a text
placeholder so years-as-text do not render as numbers. Colours encode cell
provenance: blue input, black formula, green cross-sheet, red external, amber warning.
"""
from __future__ import annotations

from typing import Any, Mapping

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# --------------------------------------------------------------------------
# Number formats

INSTITUTIONAL_FORMATS = {
    "currency": '#,##0.0_);(#,##0.0);"–"_);(@_)',
    "percent": '0.0%_);(0.0%);"–"_);(@_)',
    "multiple": '0.0"x"_);(0.0"x");"–"_);(@_)',
    "zero": '0.0_);(0.0);"–"_);(@_)',
    "ratio": '0.00_);(0.00);"–"_);(@_)',
    "count": '#,##0_);(#,##0);"–"_);(@_)',
    "year": "@",
    "absolute": '#,##0.0_);(#,##0.0);"–"_);(@_)',
    "usd_millions": '#,##0.0_);(#,##0.0);"–"_);(@_)',
    "usd_thousands": '#,##0_);(#,##0);"–"_);(@_)',
    "percentage": '0.0%_);(0.0%);"–"_);(@_)',
    "years": "@",
}

OVERRIDE_KEYS = {
    "currency": "currency_format",
    "usd_millions": "currency_format",
    "usd_thousands": "currency_format",
    "absolute": "currency_format",
    "percent": "percent_format",
    "percentage": "percent_format",
    "multiple": "multiple_format",
    "zero": "zero_format",
    "ratio": "zero_format",
    "count": "zero_format",
}

DEFAULT_COLORS = {
    "input": "#0000FF",
    "formula": "#000000",
    "cross_sheet": "#008000",
    "external": "#FF0000",
    "warning": "#FFC000",
}

DEFAULT_HEADER_FILL = "#1E2A4A"
DEFAULT_FONT = "Arial"


def number_format(kind: str, formatting: Mapping | None = None) -> str:
    """Resolve a number format, honouring a template override."""
    if kind not in INSTITUTIONAL_FORMATS:
        kind = "zero"
    base = INSTITUTIONAL_FORMATS[kind]
    if formatting:
        override_key = OVERRIDE_KEYS.get(kind)
        if override_key and formatting.get(override_key):
            base = str(formatting[override_key])
        if kind == "year" and formatting.get("year_as_text", True) is False:
            base = "0"
    return base


def color_for(role: str, formatting: Mapping | None = None) -> str:
    colors = dict(DEFAULT_COLORS)
    if formatting and formatting.get("colors"):
        colors.update({key: value for key, value in formatting["colors"].items() if value})
    return colors.get(role, colors["formula"])


def _argb(hex_color: str) -> str:
    """openpyxl wants 8-digit aRGB; accept `#RRGGBB` or `RRGGBB`."""
    value = str(hex_color).lstrip("#")
    if len(value) == 6:
        return "FF" + value.upper()
    if len(value) == 8:
        return value.upper()
    return "FF000000"


def font_for(role: str, formatting: Mapping | None = None, *, bold: bool = False, size: int = 10) -> Font:
    name = (formatting or {}).get("font") or DEFAULT_FONT
    return Font(name=name, color=_argb(color_for(role, formatting)), bold=bold, size=size)


def fill_for(hex_color: str) -> PatternFill:
    return PatternFill(fill_type="solid", start_color=_argb(hex_color), end_color=_argb(hex_color))


# --------------------------------------------------------------------------
# Input safety


def sanitize_cell_text(value: Any) -> Any:
    """Neutralize formula injection in untrusted text.

    A string beginning with `=`, `+`, `-`, `@`, tab or carriage return is prefixed
    with an apostrophe so Excel stores it as text. Numbers are never touched.
    """
    if not isinstance(value, str):
        return value
    if value[:1] in {"=", "+", "-", "@", "\t", "\r"}:
        return "'" + value
    return value


# --------------------------------------------------------------------------
# Row and sheet conventions

BORDER_TOP = Border(top=Side(style="thin", color="FF808080"))
BORDER_BOTTOM = Border(bottom=Side(style="thin", color="FF000000"))
BORDER_DOUBLE_BOTTOM = Border(bottom=Side(style="double", color="FF000000"))


def kind_style(kind: str) -> dict:
    """Style bundle for a row kind: header, item, subtotal, total, spacer."""
    if kind == "header":
        return {"bold": True, "border": BORDER_BOTTOM, "fill": True}
    if kind == "subtotal":
        return {"bold": False, "border": BORDER_TOP, "fill": False}
    if kind == "total":
        return {"bold": True, "border": BORDER_DOUBLE_BOTTOM, "fill": False}
    return {"bold": False, "border": None, "fill": False}


def apply_row_label(cell, *, kind: str, level: int, formatting: Mapping | None = None) -> None:
    bundle = kind_style(kind)
    cell.font = font_for("formula", formatting, bold=bundle["bold"])
    cell.alignment = Alignment(horizontal="left", indent=min(int(level), 8))
    if bundle["border"] is not None:
        cell.border = bundle["border"]
    if bundle["fill"] and formatting and formatting.get("header_fill"):
        cell.fill = fill_for(formatting["header_fill"])
    elif bundle["fill"]:
        cell.fill = fill_for(DEFAULT_HEADER_FILL)
        cell.font = Font(name=(formatting or {}).get("font", DEFAULT_FONT), color="FFFFFFFF", bold=True, size=10)


def apply_value_cell(
    cell,
    *,
    value_kind: str,
    role: str,
    formatting: Mapping | None = None,
    kind: str = "item",
    number_kind: str | None = None,
) -> None:
    bundle = kind_style(kind)
    cell.font = font_for(role, formatting, bold=bundle["bold"])
    cell.number_format = number_format(number_kind or value_kind, formatting)
    cell.alignment = Alignment(horizontal="right")
    if bundle["border"] is not None:
        cell.border = bundle["border"]


def apply_sheet_conventions(ws, sheet_spec: Mapping, formatting: Mapping | None = None) -> None:
    """Tab colour, widths, frozen panes and print setup from the sheet spec."""
    if sheet_spec.get("tab_color"):
        ws.sheet_properties.tabColor = _argb(sheet_spec["tab_color"])
    default_width = sheet_spec.get("default_column_width")
    if default_width:
        ws.sheet_format.defaultColWidth = float(default_width)
    for column in sheet_spec.get("columns") or []:
        index = column.get("index")
        if not index:
            continue
        letter = get_column_letter(int(index))
        if column.get("width"):
            ws.column_dimensions[letter].width = float(column["width"])
        if column.get("header"):
            cell = ws.cell(row=1, column=int(index), value=sanitize_cell_text(column["header"]))
            apply_row_label(cell, kind="header", level=0, formatting=formatting)
    frozen = sheet_spec.get("frozen_panes") or {}
    if frozen.get("row") or frozen.get("col"):
        row = int(frozen.get("row") or 0)
        col = int(frozen.get("col") or 1)
        ws.freeze_panes = f"{get_column_letter(max(col, 1))}{max(row, 1)}"
    print_setup = sheet_spec.get("print_setup") or {}
    if print_setup:
        ws.page_setup.orientation = print_setup.get("orientation", "portrait")
        if print_setup.get("fit_to_width"):
            ws.sheet_properties.pageSetUpPr.fitToPage = True
            ws.page_setup.fitToWidth = 1
        if print_setup.get("repeat_rows"):
            ws.print_title_rows = print_setup["repeat_rows"]


def write_header_row(ws, row: int, labels: list[str], formatting: Mapping | None = None) -> None:
    for column, label in enumerate(labels, start=1):
        cell = ws.cell(row=row, column=column, value=sanitize_cell_text(label))
        apply_row_label(cell, kind="header", level=0, formatting=formatting)


def year_cell(cell, year: int | str, formatting: Mapping | None = None) -> None:
    """Write a year as text so `2026` never becomes a number in a header."""
    cell.value = str(year)
    cell.number_format = number_format("year", formatting)
    cell.font = font_for("formula", formatting, bold=True)
    cell.alignment = Alignment(horizontal="center")
