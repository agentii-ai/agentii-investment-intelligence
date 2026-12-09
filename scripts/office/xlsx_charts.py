"""Native, editable Excel charts bound to worksheet ranges (FR-040–FR-048).

Charts are real Excel chart parts (not images): every series points at a range, so a
financial expert can re-type, re-source and re-format them inside Excel. The shared
token palette is applied; default Excel colours are refused by the chart gate.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from openpyxl.chart import (
    AreaChart,
    BarChart,
    DoughnutChart,
    LineChart,
    PieChart,
    Reference,
    ScatterChart,
    Series,
)
from openpyxl.chart.axis import ChartLines
from openpyxl.chart.label import DataLabelList
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import column_index_from_string, get_column_letter, range_boundaries
from openpyxl.worksheet.datavalidation import DataValidation

from .paths import GateError, UsageError, kit_root

DEFAULT_PALETTE = ["#DCAF3E", "#1E2A4A", "#7A8CA8", "#F0EDE3", "#8C6D31", "#4A5A7A", "#B08D57", "#2F3E5C"]
TOKENS_PATH = "templates/design-tokens.json"

KINDS = {
    "line",
    "column",
    "bar",
    "stacked_bar",
    "stacked_column",
    "combo",
    "scatter",
    "pie",
    "doughnut",
    "area",
    "waterfall",
}


def load_tokens() -> dict:
    path = kit_root() / TOKENS_PATH
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def token_palette() -> list[str]:
    tokens = load_tokens()
    for key in ("charts", "chart", "palette"):
        section = tokens.get(key)
        if isinstance(section, dict):
            palette = section.get("palette") or section.get("colors")
            if isinstance(palette, list) and palette:
                return [str(color) for color in palette]
        if isinstance(section, list) and section:
            return [str(color) for color in section]
    pptx = tokens.get("pptx") or {}
    if isinstance(pptx, dict) and pptx.get("chart_palette"):
        return [str(color) for color in pptx["chart_palette"]]
    color_section = (tokens.get("color") or {}) if isinstance(tokens.get("color"), dict) else {}
    derived = [color_section.get(key) for key in ("primary", "accent", "secondary", "muted", "positive", "negative")]
    palette = [color for color in derived if color]
    return palette or list(DEFAULT_PALETTE)


def _rgb(hex_color: str) -> str:
    """DrawingML srgbClr is RRGGBB, unlike SpreadsheetML's 8-digit ARGB."""
    value = str(hex_color).lstrip("#").upper()
    return value[-6:] if len(value) >= 6 else value


def _split_ref(reference: str) -> tuple[str, str]:
    if "!" not in reference:
        raise UsageError(f"chart range is not sheet-qualified: {reference}")
    sheet, cells = reference.rsplit("!", 1)
    return sheet.strip("'"), cells.replace("$", "")


def _reference(workbook, reference: str, *, min_col=None, min_row=None, max_col=None, max_row=None) -> Reference:
    sheet_name, cells = _split_ref(reference)
    if sheet_name not in workbook.sheetnames:
        raise GateError(f"chart references unknown sheet: {sheet_name}")
    worksheet = workbook[sheet_name]
    if cells:
        min_col, min_row, max_col, max_row = range_boundaries(cells)
    elif None in (min_col, min_row, max_col, max_row):
        raise UsageError(f"chart range is incomplete: {reference}")
    return Reference(worksheet, min_col=min_col, min_row=min_row, max_col=max_col, max_row=max_row)


def _series_from_reference(workbook, reference: str, title: str | None = None) -> Series:
    ref = _reference(workbook, reference)
    series = Series(ref, title=title or reference)
    return series


def _base_chart(kind: str):
    if kind == "line":
        chart = LineChart()
    elif kind in {"column", "stacked_column", "combo", "waterfall"}:
        chart = BarChart()
        chart.type = "col"
        chart.grouping = "stacked" if kind in {"stacked_column", "waterfall"} else "clustered"
        chart.overlap = 100 if kind in {"stacked_column", "waterfall"} else None
    elif kind in {"bar", "stacked_bar"}:
        chart = BarChart()
        chart.type = "bar"
        chart.grouping = "stacked" if kind == "stacked_bar" else "clustered"
        chart.overlap = 100 if kind == "stacked_bar" else None
    elif kind == "scatter":
        chart = ScatterChart()
    elif kind == "pie":
        chart = PieChart()
    elif kind == "doughnut":
        chart = DoughnutChart()
    elif kind == "area":
        chart = AreaChart()
    else:
        raise UsageError(f"unsupported chart kind: {kind}")
    return chart


def apply_chart_flags(chart, flags: Mapping | None = None) -> None:
    flags = flags or {}
    chart.roundedCorners = bool(flags.get("rounded_corners", False))
    if chart.legend is not None:
        chart.legend.overlay = bool(flags.get("legend_overlay", False))
    if chart.title is not None:
        chart.title.overlay = bool(flags.get("title_overlay", False))
    if hasattr(chart, "x_axis") and chart.x_axis is not None:
        chart.x_axis.delete = bool(flags.get("axis_delete", False))
        if flags.get("date_axis_cross") is not None:
            chart.x_axis.crossesAt = int(flags["date_axis_cross"])
        chart.x_axis.majorGridlines = None
    if hasattr(chart, "y_axis") and chart.y_axis is not None:
        chart.y_axis.delete = bool(flags.get("axis_delete", False))
        chart.y_axis.majorGridlines = ChartLines()
    chart.style = 2


def _title_text(definition: Mapping) -> str:
    title = definition.get("title", "")
    units = definition.get("units")
    return f"{title} ({units})" if units and units not in title else title


def _default_categories(
    workbook, definition: Mapping, *, skip_header: bool = False, use_series_rows: bool = True
) -> str:
    """Resolve categories from the chart's label column when the spec omits them.

    Financial model sheets put row labels in column A; using ``data_range`` as
    categories silently labels years with revenue values. Prefer the nearest text
    column (normally A) on the series' rows, and fall back to the data range only
    when no text label column exists.
    """
    explicit = definition.get("categories")
    if explicit:
        return str(explicit)
    data_range = definition.get("data_range")
    if not data_range:
        raise UsageError("chart requires a data range")
    sheet_name, cells = _split_ref(data_range)
    min_col, min_row, max_col, max_row = range_boundaries(cells)
    row_bounds = []
    if use_series_rows:
        for spec in definition.get("series") or []:
            reference = spec.get("range")
            if not reference:
                continue
            series_sheet, series_cells = _split_ref(reference)
            if series_sheet != sheet_name:
                continue
            _, series_min_row, _, series_max_row = range_boundaries(series_cells)
            row_bounds.append((series_min_row, series_max_row))
    if row_bounds:
        min_row = min(bound[0] for bound in row_bounds)
        max_row = max(bound[1] for bound in row_bounds)
    if skip_header:
        min_row += 1
    if min_row > max_row or sheet_name not in workbook.sheetnames:
        return data_range
    worksheet = workbook[sheet_name]
    candidates = [1]
    if min_col > 1 and min_col - 1 != 1:
        candidates.append(min_col - 1)
    for column in candidates:
        labels = [worksheet.cell(row=row, column=column).value for row in range(min_row, max_row + 1)]
        if labels and all(
            (isinstance(label, str) and label.strip())
            or (isinstance(label, (int, float)) and not isinstance(label, bool))
            for label in labels
        ):
            letter = get_column_letter(column)
            return f"'{sheet_name}'!${letter}${min_row}:${letter}${max_row}"
    return data_range


def build_chart(workbook, definition: Mapping):
    """Build one native chart from its definition and return it."""
    kind = definition.get("type")
    if kind not in KINDS:
        raise UsageError(f"unsupported chart type: {kind}")
    if kind == "waterfall":
        chart = _waterfall_chart(workbook, definition)
    elif kind == "combo":
        chart = _combo_chart(workbook, definition)
    else:
        chart = _base_chart(kind)
        series_specs = definition.get("series") or []
        data_ref = _reference(workbook, definition["data_range"])
        if kind in {"pie", "doughnut"}:
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(
                _reference(
                    workbook,
                    _default_categories(workbook, definition, skip_header=True, use_series_rows=False),
                )
            )
        elif kind == "scatter":
            x_ref = series_specs[0].get("x_range") if series_specs else None
            y_ref = series_specs[0].get("range") if series_specs else definition["data_range"]
            y_values = _reference(workbook, y_ref)
            title = series_specs[0].get("name") if series_specs else definition["title"]
            if not x_ref:
                sheet_name, cells = _split_ref(y_ref if series_specs else definition["data_range"])
                min_col, min_row, max_col, max_row = range_boundaries(cells)
                x_col = get_column_letter(max(min_col - 1, 1))
                x_ref = f"'{sheet_name}'!${x_col}${max(min_row, 1)}:${x_col}${max_row}"
            chart.series = [Series(y_values, _reference(workbook, x_ref), title=title)]
        elif series_specs:
            for spec in series_specs:
                chart.series.append(_series_from_reference(workbook, spec["range"], spec.get("name")))
            chart.set_categories(_reference(workbook, _default_categories(workbook, definition)))
        else:
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(_reference(workbook, _default_categories(workbook, definition, skip_header=True)))

    chart.title = _title_text(definition)
    if definition.get("x_axis_title") and hasattr(chart, "x_axis") and chart.x_axis is not None:
        chart.x_axis.title = definition["x_axis_title"]
    if definition.get("y_axis_title") and hasattr(chart, "y_axis") and chart.y_axis is not None:
        chart.y_axis.title = definition["y_axis_title"]
    wants_legend = definition.get("legend", True) and len(chart.series or []) > 1
    chart.legend = chart.legend if wants_legend else None
    if definition.get("data_labels"):
        chart.dataLabels = DataLabelList()
        chart.dataLabels.showVal = True
    palette = definition.get("palette") or token_palette()
    for index, series in enumerate(chart.series or []):
        color = _rgb(palette[index % len(palette)])
        series.graphicalProperties.solidFill = color
        series.graphicalProperties.line.solidFill = color
    apply_chart_flags(chart, definition.get("flags"))
    return chart


def _combo_chart(workbook, definition: Mapping):
    primary = _base_chart("column")
    secondary = LineChart()
    series_specs = definition.get("series") or []
    if not series_specs:
        raise UsageError("combo chart requires series")
    for index, spec in enumerate(series_specs):
        target = secondary if spec.get("chart_type") == "line" else primary
        target.series.append(_series_from_reference(workbook, spec["range"], spec.get("name")))
    primary.set_categories(_reference(workbook, _default_categories(workbook, definition)))
    secondary.y_axis.axId = 200
    secondary.y_axis.crosses = "max"
    primary += secondary
    return primary


def _waterfall_chart(workbook, definition: Mapping):
    """A native stacked-column waterfall.

    A hidden base series lifts each visible delta to its running position. Both
    series stay range-bound and editable in Excel.
    """
    sheet_name, cells = _split_ref(definition["data_range"])
    worksheet = workbook[sheet_name]
    min_col, min_row, max_col, max_row = range_boundaries(cells)
    values = []
    labels = []
    for row in range(min_row, max_row + 1):
        value = _resolve_cell_value(workbook, sheet_name, row, min_col)
        values.append(value if value is not None else 0.0)
        label = worksheet.cell(row=row, column=min_col - 1).value if min_col > 1 else f"P{row}"
        labels.append(str(label) if label is not None else f"P{row}")
    helper = workbook.create_sheet("Chart Data (waterfall)")
    helper.sheet_state = "hidden"
    helper["A1"] = "Period"
    helper["B1"] = "Base"
    helper["C1"] = "Delta"
    running = 0.0
    for offset, (label, value) in enumerate(zip(labels, values), start=2):
        # A positive step starts at the running total; a negative step starts at
        # running + value so its bar descends from the previous level.
        base = running if value >= 0 else running + value
        delta = abs(value)
        helper.cell(row=offset, column=1, value=label)
        helper.cell(row=offset, column=2, value=base)
        helper.cell(row=offset, column=3, value=delta)
        running += value
    chart = _base_chart("waterfall")
    data = Reference(helper, min_col=2, max_col=3, min_row=1, max_row=len(values) + 1)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(Reference(helper, min_col=1, min_row=2, max_row=len(values) + 1))
    # Hide the base series.
    chart.series[0].graphicalProperties.noFill = True
    chart.series[0].graphicalProperties.line.noFill = True
    return chart


# --------------------------------------------------------------------------
# Placement and QA


def _anchor(chart, worksheet, definition: Mapping) -> None:
    position = definition.get("position") or {}
    x = float(position.get("x", 8))
    y = float(position.get("y", 8))
    w = float(position.get("w", 12))
    h = float(position.get("h", 8))
    chart.width = w
    chart.height = h
    worksheet.add_chart(chart, f"{get_column_letter(max(int(x) + 1, 2))}{max(int(y) + 1, 2)}")


def add_charts(workbook, spec: Mapping) -> dict:
    """Add every declared chart and return the chart QA report."""
    charts = spec.get("charts") or []
    report = {"issues": [], "charts": []}
    if not charts:
        return report
    chart_sheet = None
    dashboard_name = next((s["name"] for s in spec["sheets"] if s.get("role") == "chart"), None)
    dashboard = next((s["name"] for s in spec["sheets"] if s.get("role") == "dashboard"), None)
    for index, definition in enumerate(charts):
        try:
            chart = build_chart(workbook, definition)
            _deterministic_axes(chart, index)
        except GateError as exc:
            report["issues"].append(f"{definition.get('id', 'chart')}: {exc}")
            continue
        target_name = definition.get("sheet") or dashboard or chart_sheet
        if target_name is None:
            if "Charts" not in workbook.sheetnames:
                chart_home = workbook.create_sheet("Charts")
                chart_home["A1"] = "Chart"
                chart_home["A1"].font = Font(name="Arial", size=10, bold=True, color="FF6B7280")
            target_name = "Charts"
        if target_name == "Chart Data (waterfall)" or target_name not in workbook.sheetnames:
            target_name = workbook.sheetnames[-1]
        worksheet = workbook[target_name]
        _anchor(chart, worksheet, definition)
        position = definition.get("position") or {}
        source_row = max(int(position.get("y", 8)) + int(position.get("h", 8)) + 2, 12)
        source_col = max(int(position.get("x", 8)) + 1, 2)
        source_cell = worksheet.cell(row=source_row, column=source_col, value=f"Source: {definition.get('source', '')}")
        source_cell.font = Font(name="Arial", size=8, italic=True, color="FF6B7280")
        report["charts"].append({"id": definition.get("id"), "sheet": target_name})
        issues = validate_chart(workbook, definition)
        issues.extend(latest_period_issue(workbook, definition))
        issues.extend(_format_drift(workbook, definition))
        report["issues"].extend(issues)
    return report


def _deterministic_axes(chart, index: int) -> None:
    """Pin axis ids and cross references so an identical spec rebuilds an identical chart part.

    openpyxl assigns the default ids (x=10, y=100) to both axes and writes
    ``crossAx`` from those defaults. Renumbering an axis without renumbering the
    partner leaves ``crossAx`` pointing at an axis that does not exist, which
    makes Excel 16 prompt to repair the whole workbook. Combo charts share the
    category axis and get a separate secondary value axis.
    """
    x_id = 1000 + index * 10
    y_id = 2000 + index * 10
    charts = list(getattr(chart, "_charts", None) or [chart])
    for position, current in enumerate(charts):
        x_axis = getattr(current, "x_axis", None)
        y_axis = getattr(current, "y_axis", None)
        if x_axis is not None:
            x_axis.axId = x_id
        if y_axis is not None:
            y_axis.axId = y_id if position == 0 else y_id + 5 * position
    for current in charts:
        x_axis = getattr(current, "x_axis", None)
        y_axis = getattr(current, "y_axis", None)
        if x_axis is not None:
            x_axis.crossAx = y_id
        if y_axis is not None:
            y_axis.crossAx = x_id
    if chart.legend is not None:
        chart.legend.position = "b"


def _format_drift(workbook, definition: Mapping) -> list[str]:
    """Number-format drift inside one chart's own data range."""
    try:
        sheet_name, cells = _split_ref(definition.get("data_range", ""))
        min_col, min_row, max_col, max_row = range_boundaries(cells)
    except (UsageError, ValueError):
        return []
    if sheet_name not in workbook.sheetnames:
        return []
    worksheet = workbook[sheet_name]
    formats = {
        worksheet.cell(row=row, column=col).number_format
        for row in range(min_row, max_row + 1)
        for col in range(min_col, max_col + 1)
        if worksheet.cell(row=row, column=col).value is not None
    }
    if len(formats) > 1:
        return [f"{definition.get('id')}: number-format drift inside the chart range ({len(formats)} formats)"]
    return []


def _resolve_cell_value(workbook, sheet_name: str, row: int, column: int, depth: int = 0):
    """Resolve a literal or a simple chain of cell-reference formulas (≤4 hops)."""
    if sheet_name not in workbook.sheetnames or depth > 4:
        return None
    value = workbook[sheet_name].cell(row=row, column=column).value
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.startswith("="):
        reference = value[1:].strip()
        if "!" in reference:
            sheet, coordinate = reference.split("!", 1)
            sheet = sheet.strip("'")
            coordinate = coordinate.replace("$", "")
            match = re.match(r"([A-Za-z]{1,3})(\d+)", coordinate)
            if match:
                return _resolve_cell_value(
                    workbook,
                    sheet,
                    int(match.group(2)),
                    column_index_from_string(match.group(1).upper()),
                    depth + 1,
                )
    return None


def _range_values(workbook, reference: str) -> list[float]:
    sheet_name, cells = _split_ref(reference)
    if sheet_name not in workbook.sheetnames:
        return []
    worksheet = workbook[sheet_name]
    min_col, min_row, max_col, max_row = range_boundaries(cells)
    values = []
    for row in worksheet.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col):
        for cell in row:
            resolved = _resolve_cell_value(workbook, sheet_name, cell.row, cell.column)
            if resolved is not None:
                values.append(resolved)
    return values


def validate_chart(workbook, definition: Mapping) -> list[str]:
    """Chart gate: range-bound, non-empty, non-constant, titled, sourced."""
    issues: list[str] = []
    cid = definition.get("id") or definition.get("title") or "chart"
    if not definition.get("title"):
        issues.append(f"{cid}: no title")
    if not definition.get("source"):
        issues.append(f"{cid}: no source")
    allowed_palette = {color.upper().lstrip("#") for color in token_palette()}
    requested_palette = definition.get("palette")
    if requested_palette:
        undeclared = [
            color for color in requested_palette
            if str(color).upper().lstrip("#") not in allowed_palette
        ]
        if undeclared:
            issues.append(f"{cid}: undeclared chart palette colour(s): {', '.join(map(str, undeclared))}")
    if not definition.get("data_range"):
        issues.append(f"{cid}: no data range")
        return issues
    if definition.get("type") in {"line", "column", "bar", "stacked_bar", "stacked_column", "combo", "scatter", "area"}:
        if not definition.get("x_axis_title"):
            issues.append(f"{cid}: no x-axis title/unit")
        if not definition.get("y_axis_title"):
            issues.append(f"{cid}: no y-axis title/unit")
    try:
        values = _range_values(workbook, definition["data_range"])
    except (UsageError, GateError) as exc:
        return [f"{cid}: {exc}"]
    if not values:
        issues.append(f"{cid}: empty series")
    elif len(set(values)) == 1:
        issues.append(f"{cid}: constant series")
    series_count = len(definition.get("series") or []) or 1
    if series_count > 8:
        issues.append(f"{cid}: legend clutter ({series_count} series)")
    if definition.get("type") in {"pie", "doughnut"} and len(values) > 12:
        issues.append(f"{cid}: too many slices for a pie")
    try:
        _, cells = _split_ref(definition["data_range"])
        min_col, min_row, max_col, max_row = range_boundaries(cells)
    except (UsageError, ValueError):
        return issues
    if definition.get("type") in {"line", "column", "bar", "stacked_bar", "stacked_column"}:
        if (max_row - min_row + 1) == 1 and (max_col - min_col + 1) > 3:
            issues.append(f"{cid}: category/value orientation looks transposed")
    sheet_name, _ = _split_ref(definition["data_range"])
    if sheet_name in workbook.sheetnames:
        worksheet = workbook[sheet_name]
        long_labels = [
            str(worksheet.cell(row=row, column=min_col).value)
            for row in range(min_row, max_row + 1)
            if isinstance(worksheet.cell(row=row, column=min_col).value, str)
            and len(str(worksheet.cell(row=row, column=min_col).value)) > 30
        ]
        if long_labels:
            issues.append(f"{cid}: unreadable category labels ({len(long_labels)} over 30 characters)")
    return issues


def latest_period_issue(workbook, definition: Mapping) -> list[str]:
    """Flag a chart that stops before the model's latest year in its own header row."""
    try:
        sheet_name, cells = _split_ref(definition.get("data_range", ""))
    except UsageError:
        return []
    if sheet_name not in workbook.sheetnames:
        return []
    worksheet = workbook[sheet_name]
    chart_years = [int(cell.value) for cell in worksheet[1] if isinstance(cell.value, (int, float)) and 1900 < cell.value < 2100]
    if not chart_years:
        return []
    _, _, max_col, _ = range_boundaries(cells)
    range_years = [int(worksheet.cell(row=1, column=col).value) for col in range(1, max_col + 1)
                   if isinstance(worksheet.cell(row=1, column=col).value, (int, float))]
    if range_years and max(range_years) < max(chart_years):
        return [f"{definition.get('id')}: chart stops at {max(range_years)} but the model runs to {max(chart_years)}"]
    return []


# --------------------------------------------------------------------------
# KPI callouts, conditional formatting, dashboard


def add_kpi_callouts(worksheet, callouts: Sequence[Mapping]) -> None:
    for callout in callouts:
        anchor = callout.get("cell", "B2")
        label = str(callout.get("label", ""))
        value = callout.get("value")
        worksheet[anchor] = label
        worksheet[anchor].font = Font(name="Arial", size=9, bold=True, color="FF6B7280")
        value_cell = worksheet.cell(row=worksheet[anchor].row + 1, column=worksheet[anchor].column)
        value_cell.value = value
        value_cell.font = Font(name="Georgia", size=20, bold=True, color="FF1E2A4A")
        value_cell.number_format = callout.get("format", "#,##0.0")
        value_cell.alignment = Alignment(horizontal="left")


def add_conditional_formatting(worksheet, cell_range: str, rule: str = "checks") -> None:
    if rule == "checks":
        worksheet.conditional_formatting.add(
            cell_range,
            CellIsRule(operator="equal", formula=['"PASS"'], fill=PatternFill(fill_type="solid", start_color="FFC6EFCE", end_color="FFC6EFCE")),
        )
        worksheet.conditional_formatting.add(
            cell_range,
            CellIsRule(operator="equal", formula=['"FAIL"'], fill=PatternFill(fill_type="solid", start_color="FFFFC7CE", end_color="FFFFC7CE")),
        )
    elif rule == "scale":
        worksheet.conditional_formatting.add(
            cell_range,
            ColorScaleRule(start_type="min", start_color="FFF8696B", mid_type="percentile", mid_value=50,
                           mid_color="FFFFEB84", end_type="max", end_color="FF63BE7B"),
        )


def add_dashboard(workbook, spec: Mapping) -> dict:
    """Compose the dashboard sheet: KPI callouts, callout range and validation."""
    dashboard_name = next((s["name"] for s in spec["sheets"] if s.get("role") == "dashboard"), None)
    if not dashboard_name:
        return {"ok": True, "dashboard": None}
    worksheet = workbook[dashboard_name]
    # Rows already present on the dashboard become KPI callouts: label in A, value
    # in B. Styling only — the value stays a formula bound to the model.
    kpis = 0
    for row in range(2, min(worksheet.max_row, 40) + 1):
        value = worksheet.cell(row=row, column=2).value
        label = worksheet.cell(row=row, column=1).value
        if value is None or label is None or worksheet.cell(row=row, column=1).font.bold:
            continue
        if isinstance(value, str) and not value.startswith("="):
            continue
        worksheet.cell(row=row, column=1).font = Font(name="Arial", size=9, bold=True, color="FF6B7280")
        styled = worksheet.cell(row=row, column=2)
        styled.font = Font(name="Georgia", size=20, bold=True, color="FF1E2A4A")
        styled.number_format = "#,##0.0"
        styled.alignment = Alignment(horizontal="left")
        kpis += 1
        if kpis >= 6:
            break
    dashboard = spec.get("dashboard") or {}
    add_kpi_callouts(worksheet, dashboard.get("kpis") or [])
    for rule in dashboard.get("conditional_formats") or []:
        add_conditional_formatting(worksheet, rule["range"], rule.get("rule", "checks"))
    for selector in dashboard.get("selectors") or []:
        validation = DataValidation(type="list", formula1=selector.get("options", '"Base,Bull,Bear"'), allow_blank=False)
        worksheet.add_data_validation(validation)
        validation.add(selector.get("range", "B20"))
    not_applied = []
    if dashboard.get("sparklines"):
        worksheet["A1"].comment = None
        not_applied.append("sparklines: not supported by openpyxl; substitute a native chart or table")
    return {
        "ok": True,
        "dashboard": dashboard_name,
        "kpis": kpis + len(dashboard.get("kpis") or []),
        "not_applied": not_applied,
    }
