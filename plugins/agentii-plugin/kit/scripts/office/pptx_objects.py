"""Native PowerPoint objects: text, tables, charts, notes, zones (FR-070–FR-080)."""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

import openpyxl
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Emu, Pt

from . import model_values, pptx_tokens
from .paths import GateError, UsageError

SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5


def _emu(inches: float) -> Emu:
    return Emu(int(round(inches * 914400)))


def add_textbox(
    slide,
    *,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    font: str,
    size_pt: float,
    color: str,
    bold: bool = False,
    align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP,
    italic: bool = False,
):
    box = slide.shapes.add_textbox(_emu(x), _emu(y), _emu(w), _emu(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    frame.margin_left = 0
    frame.margin_right = 0
    frame.margin_top = 0
    frame.margin_bottom = 0
    for index, line in enumerate(str(text).split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        run = paragraph.add_run()
        run.text = line
        run.font.name = font
        run.font.size = Pt(size_pt)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = pptx_tokens.rgb(color)
    return box


def add_nav_band(slide, tokens: Mapping, section: str, deck_title: str = "") -> None:
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, _emu(0), _emu(0), _emu(SLIDE_W_IN), _emu(0.34))
    band.fill.solid()
    band.fill.fore_color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "nav"))
    band.line.fill.background()
    band.shadow.inherit = False
    add_textbox(
        slide,
        x=0.42,
        y=0.07,
        w=9.0,
        h=0.22,
        text=((deck_title + "  ·  ") if deck_title else "") + section.upper(),
        font=pptx_tokens.font_minor(tokens),
        size_pt=pptx_tokens.role_pt(tokens, "nav_label_pt"),
        color=pptx_tokens.color(tokens, "accent_foreground"),
    )


def add_title(slide, tokens: Mapping, title: str, *, top: float = 0.52) -> None:
    add_textbox(
        slide,
        x=0.55,
        y=top,
        w=12.2,
        h=0.78,
        text=title,
        font=pptx_tokens.font_major(tokens),
        size_pt=pptx_tokens.scaled_pt(tokens, tokens["deck"]["title_pt"]),
        color=pptx_tokens.color(tokens, "primary_foreground"),
        bold=True,
    )


def add_takeaway(slide, tokens: Mapping, message: str) -> None:
    add_textbox(
        slide,
        x=0.55,
        y=1.42,
        w=12.2,
        h=0.5,
        text=message,
        font=pptx_tokens.font_major(tokens),
        size_pt=pptx_tokens.scaled_pt(tokens, tokens["deck"]["roles"]["pillar_title_pt"]),
        color=pptx_tokens.color(tokens, "accent"),
    )


def add_source_footer(slide, tokens: Mapping, citation: str) -> None:
    add_textbox(
        slide,
        x=0.55,
        y=7.06,
        w=10.6,
        h=0.24,
        text=f"Source: {citation}" if citation else "Source: not supplied",
        font=pptx_tokens.font_minor(tokens),
        size_pt=pptx_tokens.role_pt(tokens, "footer_pt"),
        color=pptx_tokens.color(tokens, "muted"),
    )


def add_page_number(slide, tokens: Mapping, number: int, total: int) -> None:
    add_textbox(
        slide,
        x=11.9,
        y=7.06,
        w=0.9,
        h=0.24,
        text=f"{number} / {total}",
        font=pptx_tokens.font_minor(tokens),
        size_pt=pptx_tokens.role_pt(tokens, "footer_pt"),
        color=pptx_tokens.color(tokens, "muted"),
        align=PP_ALIGN.RIGHT,
    )


def add_exhibit_label(slide, tokens: Mapping, label: str, *, top: float = 2.02) -> None:
    add_textbox(
        slide,
        x=0.55,
        y=top,
        w=12.0,
        h=0.26,
        text=label,
        font=pptx_tokens.font_minor(tokens),
        size_pt=pptx_tokens.role_pt(tokens, "caption_pt"),
        color=pptx_tokens.color(tokens, "muted"),
        italic=True,
    )


def add_table(slide, definition: Mapping, tokens: Mapping) -> object:
    columns = definition["columns"]
    rows = definition.get("rows") or []
    position = definition.get("position") or {}
    x = float(position.get("x", 0.6))
    y = float(position.get("y", 2.35))
    w = float(position.get("w", 12.1))
    h = float(position.get("h", min(4.4, 0.38 * (len(rows) + 1) + 0.2)))
    shape = slide.shapes.add_table(len(rows) + 1, len(columns), _emu(x), _emu(y), _emu(w), _emu(h))
    table = shape.table
    header_fill = pptx_tokens.rgb(pptx_tokens.color(tokens, "accent"))
    rule = pptx_tokens.rgb(pptx_tokens.color(tokens, "table_rule"))
    for index, label in enumerate(columns):
        cell = table.cell(0, index)
        cell.text = str(label)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_fill
        for paragraph in cell.text_frame.paragraphs:
            for run in paragraph.runs:
                run.font.name = pptx_tokens.font_minor(tokens)
                run.font.size = Pt(pptx_tokens.role_pt(tokens, "table_header_pt"))
                run.font.bold = True
                run.font.color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "accent_foreground"))
    total_index = definition.get("totals_row_index")
    highlight = set(definition.get("highlight_rows") or [])
    number_formats = definition.get("number_formats") or []
    row_number_formats = definition.get("row_number_formats") or []
    for row_index, row in enumerate(rows, start=1):
        row_pattern = row_number_formats[row_index - 1] if row_index - 1 < len(row_number_formats) else None
        for col_index, value in enumerate(row):
            cell = table.cell(row_index, col_index)
            pattern = row_pattern if row_pattern else (
                number_formats[col_index] if col_index < len(number_formats) else None
            )
            cell.text = _format_cell(value, pattern)
            cell.fill.solid()
            if total_index is not None and row_index == total_index:
                cell.fill.fore_color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "paper_tint"))
            elif row_index in highlight:
                cell.fill.fore_color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "primary"))
            else:
                cell.fill.fore_color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "paper"))
            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.LEFT if col_index == 0 else PP_ALIGN.RIGHT
                for run in paragraph.runs:
                    run.font.name = pptx_tokens.font_minor(tokens)
                    run.font.size = Pt(pptx_tokens.role_pt(tokens, "table_body_pt"))
                    run.font.bold = bool(total_index is not None and row_index == total_index)
                    run.font.color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "primary_foreground"))
    return table


def _format_cell(value, pattern: str | None) -> str:
    if value is None:
        return "–"
    if isinstance(value, (int, float)):
        if pattern and "%" in pattern:
            return f"{value:.1%}" if abs(value) < 2 else f"{value:.0f}%"
        if pattern and "#,##0" in pattern:
            return f"{value:,.0f}"
        if pattern and "0.0" in pattern:
            return f"{value:,.1f}"
        if isinstance(value, float) and not value.is_integer():
            return f"{value:,.2f}"
        return f"{value:,.0f}"
    return str(value)


def read_chart_data(definition: Mapping, model_path, cached: Mapping | None = None) -> CategoryChartData:
    """Read a chart's series from the model workbook (native, editable series)."""
    if model_path is None:
        raise UsageError(f"deck chart {definition.get('id')} requires a model workbook")
    workbook = openpyxl.load_workbook(model_path, data_only=True)
    cached = dict(cached) if cached is not None else model_values.load_values(model_path)
    data = CategoryChartData()
    categories: list[str] = []
    refs = definition.get("series") or []
    if not refs:
        workbook.close()
        raise UsageError(f"chart {definition.get('id')} declares no series")
    for series in refs:
        sheet_name, cells = _split_ref(series["ref"])
        if sheet_name not in workbook.sheetnames:
            workbook.close()
            raise GateError(f"chart series references unknown sheet {sheet_name}")
        values = _range_values(workbook[sheet_name], cells, sheet_name=sheet_name, cached=cached)
        if not categories:
            categories = [str(label) for label in values["labels"]]
        data.add_series(series.get("name", series["ref"]), values["values"])
    workbook.close()
    if not categories:
        raise UsageError(f"chart {definition.get('id')} has no category values in {Path(model_path).name}")
    data.categories = categories
    return data


def _split_ref(reference: str) -> tuple[str, str]:
    if "!" not in reference:
        raise UsageError(f"chart reference is not sheet-qualified: {reference}")
    sheet, cells = reference.rsplit("!", 1)
    return sheet.strip("'"), cells.replace("$", "")


def _range_values(worksheet, cells: str, *, sheet_name: str = "", cached: Mapping | None = None) -> dict:
    from openpyxl.utils import range_boundaries

    min_col, min_row, max_col, max_row = range_boundaries(cells)
    if max_col > min_col:
        label_col, value_col = min_col, max_col
    else:
        label_col = min_col - 1 if min_col > 1 else min_col
        value_col = min_col
    labels = []
    values = []
    for row in range(min_row, max_row + 1):
        value = worksheet.cell(row=row, column=value_col).value
        label = worksheet.cell(row=row, column=label_col).value
        if value is None and cached:
            from openpyxl.utils import get_column_letter

            value = cached.get(f"{sheet_name}!{get_column_letter(value_col)}{row}")
            if label is None:
                label = cached.get(f"{sheet_name}!{get_column_letter(label_col)}{row}")
        if not isinstance(value, (int, float)):
            continue
        labels.append("" if label is None else str(label))
        values.append(float(value))
    return {"labels": labels, "values": values}


def add_chart(slide, definition: Mapping, data: CategoryChartData, tokens: Mapping) -> object:
    position = definition.get("position") or {}
    x = float(position.get("x", 0.6))
    y = float(position.get("y", 2.35))
    w = float(position.get("w", 12.1))
    h = float(position.get("h", 4.3))
    if definition.get("image_exception"):
        return _add_image_exception(slide, definition, tokens, x, y, w, h)
    if definition.get("chart_type") == "waterfall":
        return _add_waterfall_chart(slide, definition, data, tokens, x, y, w, h)
    chart_type = _chart_type(definition.get("chart_type", "bar"))
    frame = slide.shapes.add_chart(chart_type, _emu(x), _emu(y), _emu(w), _emu(h), data)
    if definition.get("id"):
        frame.name = str(definition["id"])
    chart = frame.chart
    if definition.get("title"):
        chart.has_title = True
        chart.chart_title.text_frame.text = definition["title"]
    try:
        if definition.get("x_axis_label"):
            chart.category_axis.has_title = True
            chart.category_axis.axis_title.text_frame.text = str(definition["x_axis_label"])
        if definition.get("y_axis_label"):
            chart.value_axis.has_title = True
            chart.value_axis.axis_title.text_frame.text = str(definition["y_axis_label"])
    except (AttributeError, ValueError):
        pass
    chart.has_legend = len(definition.get("series") or []) > 1
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
    palette = definition.get("color_palette") or pptx_tokens.chart_palette(tokens)
    for index, series in enumerate(chart.series):
        color = pptx_tokens.rgb(palette[index % len(palette)])
        series.format.fill.solid()
        series.format.fill.fore_color.rgb = color
        series.format.line.color.rgb = color
    return chart


def _add_waterfall_chart(slide, definition: Mapping, data: CategoryChartData, tokens: Mapping,
                         x: float, y: float, w: float, h: float):
    """A native stacked-column waterfall (hidden base + visible delta).

    python-pptx has no waterfall chart type; the two-series stacked form is the
    same construction the Excel writer uses and stays editable in PowerPoint.
    """
    values = [float(value or 0) for value in list(data._series[0].values)]
    categories = [str(label) for label in data.categories]
    name = str(data._series[0].name or "Bridge")
    base: list[float] = []
    delta: list[float] = []
    running = 0.0
    for value in values:
        start = running if value >= 0 else running + value
        base.append(start)
        delta.append(abs(value))
        running += value
    waterfall = CategoryChartData()
    waterfall.categories = categories
    waterfall.add_series("Base", base)
    waterfall.add_series(name, delta)
    frame = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, _emu(x), _emu(y), _emu(w), _emu(h), waterfall)
    if definition.get("id"):
        frame.name = str(definition["id"])
    chart = frame.chart
    chart.has_legend = False
    base_series, delta_series = chart.series[0], chart.series[1]
    base_series.format.fill.background()
    palette = definition.get("color_palette") or pptx_tokens.chart_palette(tokens)
    delta_series.format.fill.solid()
    delta_series.format.fill.fore_color.rgb = pptx_tokens.rgb(palette[0])
    delta_series.format.line.color.rgb = pptx_tokens.rgb(palette[0])
    delta_series.data_labels.show_value = True
    if definition.get("title"):
        chart.has_title = True
        chart.chart_title.text_frame.text = definition["title"]
    try:
        if definition.get("x_axis_label"):
            chart.category_axis.has_title = True
            chart.category_axis.axis_title.text_frame.text = str(definition["x_axis_label"])
        if definition.get("y_axis_label"):
            chart.value_axis.has_title = True
            chart.value_axis.axis_title.text_frame.text = str(definition["y_axis_label"])
    except (AttributeError, ValueError):
        pass
    return chart


def _add_image_exception(slide, definition: Mapping, tokens: Mapping,
                         x: float, y: float, w: float, h: float):
    """Declared image exception for an exhibit PowerPoint cannot express natively."""
    image_path = str(definition.get("image_path") or "")
    if not image_path:
        raise UsageError(
            f"deck chart {definition.get('id')} declares image_exception without image_path"
        )
    relative = Path(image_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise UsageError(f"image_exception path must be workspace-relative: {image_path}")
    root = Path(definition.get("_image_root") or Path.cwd())
    candidate = (root / relative).resolve()
    if root.resolve() not in candidate.parents and candidate != root.resolve():
        raise UsageError(f"image_exception escapes the spec directory: {image_path}")
    if not candidate.is_file():
        raise UsageError(f"image_exception asset not found: {image_path}")
    picture = slide.shapes.add_picture(str(candidate), _emu(x), _emu(y), _emu(w), _emu(h))
    picture.name = f"exhibit:image"
    return picture


def _chart_type(name: str):
    mapping = {
        "bar": XL_CHART_TYPE.BAR_CLUSTERED,
        "stacked-bar": XL_CHART_TYPE.BAR_STACKED,
        "line": XL_CHART_TYPE.LINE_MARKERS,
        "area": XL_CHART_TYPE.AREA,
        "scatter": XL_CHART_TYPE.XY_SCATTER_LINES,
        "pie": XL_CHART_TYPE.PIE,
        "doughnut": XL_CHART_TYPE.DOUGHNUT,
        "waterfall": XL_CHART_TYPE.COLUMN_STACKED,
    }
    if name == "combo":
        raise UsageError(
            "combo charts are not supported in a native PowerPoint deck; declare a bar or line exhibit"
        )
    if name not in mapping:
        raise UsageError(f"unsupported deck chart type: {name}")
    return mapping[name]


def write_notes(slide, tokens: Mapping, text: str, traces: Sequence[str]) -> None:
    """Speaker notes carry the narrative and the per-figure trace.

    The trace is written only here — never on the slide canvas.
    """
    notes = slide.notes_slide.notes_text_frame
    parts = [text.strip()] if text and text.strip() else []
    if traces:
        parts.append("Trace:\n" + "\n".join(f"- {trace}" for trace in traces))
    notes.text = "\n\n".join(parts) if parts else "Trace: not supplied"
    for paragraph in notes.paragraphs:
        for run in paragraph.runs:
            run.font.size = Pt(9)
            run.font.name = pptx_tokens.font_minor(tokens)


def add_pillar_tiles(slide, tokens: Mapping, pillars: Sequence[Mapping]) -> None:
    width = 3.75
    gap = 0.25
    x = 0.55
    for pillar in pillars[:3]:
        box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, _emu(x), _emu(2.35), _emu(width), _emu(2.6))
        box.fill.solid()
        box.fill.fore_color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "paper_tint"))
        box.line.color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "table_rule"))
        add_textbox(
            slide,
            x=x + 0.18,
            y=2.5,
            w=width - 0.36,
            h=0.5,
            text=str(pillar.get("title", "")),
            font=pptx_tokens.font_major(tokens),
            size_pt=pptx_tokens.role_pt(tokens, "pillar_title_pt"),
            color=pptx_tokens.color(tokens, "accent"),
            bold=True,
        )
        add_textbox(
            slide,
            x=x + 0.18,
            y=3.05,
            w=width - 0.36,
            h=1.7,
            text=str(pillar.get("body", "")),
            font=pptx_tokens.font_major(tokens),
            size_pt=pptx_tokens.role_pt(tokens, "pillar_body_pt"),
            color=pptx_tokens.color(tokens, "body_text"),
        )
        x += width + gap


def add_disclaimer(slide, tokens: Mapping, text: str) -> None:
    add_textbox(
        slide,
        x=0.55,
        y=1.6,
        w=12.2,
        h=5.0,
        text=text,
        font=pptx_tokens.font_major(tokens),
        size_pt=pptx_tokens.role_pt(tokens, "disclaimer_body_pt"),
        color=pptx_tokens.color(tokens, "body_text"),
    )
