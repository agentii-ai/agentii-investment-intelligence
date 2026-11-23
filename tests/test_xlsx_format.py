"""Institutional number formats and the blue/black/green taxonomy (FR-021–FR-029)."""
from __future__ import annotations

import openpyxl
import pytest

from office import xlsx_format

pytestmark = pytest.mark.office


def test_currency_format_has_thousands_parentheses_zero_dash():
    fmt = xlsx_format.number_format("currency")
    assert "#,##0.0" in fmt
    assert "(" in fmt and ")" in fmt
    assert '"–"' in fmt
    assert "@" in fmt


def test_percent_and_multiple_and_year():
    assert "%" in xlsx_format.number_format("percent")
    assert '"x"' in xlsx_format.number_format("multiple")
    assert xlsx_format.number_format("year") == "@"


def test_template_override_wins():
    formatting = {
        "currency_format": '#,##0;(#,##0)',
        "percent_format": "0.00%",
        "multiple_format": '0.00"x"',
        "zero_format": "0.000",
    }
    assert xlsx_format.number_format("currency", formatting) == '#,##0;(#,##0)'
    assert xlsx_format.number_format("percent", formatting) == "0.00%"
    assert xlsx_format.number_format("multiple", formatting) == '0.00"x"'
    assert xlsx_format.number_format("zero", formatting) == "0.000"


def test_year_as_text_override():
    assert xlsx_format.number_format("year", {"year_as_text": False}) == "0"


def test_colour_taxonomy():
    assert xlsx_format.color_for("input") == "#0000FF"
    assert xlsx_format.color_for("formula") == "#000000"
    assert xlsx_format.color_for("cross_sheet") == "#008000"
    assert xlsx_format.color_for("external") == "#FF0000"
    assert xlsx_format.color_for("warning") == "#FFC000"
    custom = {"colors": {"input": "#123456"}}
    assert xlsx_format.color_for("input", custom) == "#123456"


@pytest.mark.parametrize("payload", ["=1+1", "+SUM(A1)", "-2+3", "@cmd", "\t=x"])
def test_formula_injection_is_sanitized(payload):
    assert xlsx_format.sanitize_cell_text(payload).startswith("'")


def test_plain_text_and_numbers_unchanged():
    assert xlsx_format.sanitize_cell_text("Revenue") == "Revenue"
    assert xlsx_format.sanitize_cell_text(123) == 123
    assert xlsx_format.sanitize_cell_text(-4.5) == -4.5


def test_sheet_conventions():
    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    sheet_spec = {
        "name": "Inputs",
        "role": "inputs",
        "tab_color": "#0000FF",
        "frozen_panes": {"row": 3, "col": 2},
        "columns": [{"index": 1, "width": 30, "header": "Input"}, {"index": 2, "width": 12}],
        "print_setup": {"orientation": "landscape", "fit_to_width": True, "repeat_rows": "1:1"},
    }
    xlsx_format.apply_sheet_conventions(worksheet, sheet_spec)
    assert worksheet.sheet_properties.tabColor.rgb.endswith("0000FF")
    assert worksheet.freeze_panes == "B3"
    assert worksheet.column_dimensions["A"].width == 30
    assert worksheet["A1"].value == "Input"
    assert worksheet.page_setup.orientation == "landscape"
    assert worksheet.print_title_rows in {"1:1", "$1:$1"}


def test_year_cell_is_text():
    workbook = openpyxl.Workbook()
    cell = workbook.active["A1"]
    xlsx_format.year_cell(cell, 2026)
    assert cell.value == "2026"
    assert cell.number_format == "@"


def test_header_row_styling():
    workbook = openpyxl.Workbook()
    xlsx_format.write_header_row(workbook.active, 1, ["A", "=B"])
    assert workbook.active["A1"].font.bold is True
    assert workbook.active["B1"].value == "'=B"
