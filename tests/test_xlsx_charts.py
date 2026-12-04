"""Native chart construction, QA and reproducibility (FR-040–FR-048)."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import openpyxl
import pytest
from lxml import etree

from office import xlsx_charts
from office.office_gates import gate_chart

pytestmark = pytest.mark.office

NEGATIVE = Path(__file__).resolve().parent / "fixtures" / "office" / "negative" / "chart"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks"


def _workbook(tmp_path: Path) -> Path:
    path = tmp_path / "data.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(["Year", "Revenue", "Segment A", "Segment B"])
    for year, value in ((2024, 100.0), (2025, 120.0), (2026, 145.0)):
        sheet.append([year, value, value * 0.6, value * 0.4])
    workbook.save(path)
    return path


def _definition(kind: str, **overrides) -> dict:
    definition = {
        "id": f"{kind}-chart",
        "type": kind,
        "data_range": "'Data'!$B$1:$B$4",
        "series": [{"name": "Revenue", "range": "'Data'!$B$2:$B$4"}],
        "title": "Revenue grows 20% a year",
        "x_axis_title": "Fiscal year",
        "y_axis_title": "USD millions",
        "units": "USD m",
        "source": "Sample 10-K; Agentii model",
        "position": {"x": 1, "y": 1, "w": 10, "h": 7},
        "flags": {
            "rounded_corners": False,
            "legend_overlay": False,
            "title_overlay": False,
            "axis_delete": False,
        },
    }
    definition.update(overrides)
    return definition


@pytest.mark.parametrize(
    "kind",
    ["line", "column", "bar", "stacked_bar", "stacked_column", "combo", "scatter", "pie", "doughnut", "area", "waterfall"],
)
def test_every_chart_kind_builds(tmp_path, kind):
    path = _workbook(tmp_path)
    workbook = openpyxl.load_workbook(path)
    definition = _definition(kind)
    if kind == "combo":
        definition["series"] = [
            {"name": "Revenue", "range": "'Data'!$B$2:$B$4"},
            {"name": "Margin", "range": "'Data'!$C$2:$C$4", "chart_type": "line"},
        ]
        definition["data_range"] = "'Data'!$B$1:$C$4"
    if kind in {"stacked_bar", "stacked_column"}:
        definition["series"] = [
            {"name": "Segment A", "range": "'Data'!$C$2:$C$4"},
            {"name": "Segment B", "range": "'Data'!$D$2:$D$4"},
        ]
        definition["data_range"] = "'Data'!$C$1:$D$4"
    chart = xlsx_charts.build_chart(workbook, definition)
    assert chart.title is not None
    assert len(chart.series) >= 1
    xlsx_charts._anchor(chart, workbook["Data"], definition)
    out = tmp_path / f"{kind}.xlsx"
    workbook.save(out)
    with zipfile.ZipFile(out) as archive:
        charts = [name for name in archive.namelist() if name.startswith("xl/charts/chart")]
        assert charts, f"{kind}: no native chart part written"
        xml = archive.read(charts[0]).decode("utf-8")
        assert "Data" in xml and "<numRef>" in xml  # series is range-bound
        assert "roundedCorners" in xml


def test_chart_flags_and_palette(tmp_path):
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    chart = xlsx_charts.build_chart(
        workbook,
        _definition(
            "line",
            flags={"rounded_corners": False, "legend_overlay": False, "title_overlay": False, "axis_delete": False, "date_axis_cross": 2024},
        ),
    )
    xlsx_charts._anchor(chart, workbook["Data"], _definition("line"))
    out = tmp_path / "flags.xlsx"
    workbook.save(out)
    with zipfile.ZipFile(out) as archive:
        xml = archive.read("xl/charts/chart1.xml").decode("utf-8")
    assert 'roundedCorners val="0"' in xml
    assert "DCAF3E" in xml.upper() or "1E2A4A" in xml.upper()


def test_single_series_has_no_legend_and_multi_series_does(tmp_path):
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    single = xlsx_charts.build_chart(workbook, _definition("line"))
    assert single.legend is None
    multi = xlsx_charts.build_chart(
        workbook,
        _definition(
            "stacked_column",
            data_range="'Data'!$C$1:$D$4",
            series=[
                {"name": "Segment A", "range": "'Data'!$C$2:$C$4"},
                {"name": "Segment B", "range": "'Data'!$D$2:$D$4"},
            ],
        ),
    )
    assert multi.legend is not None


def test_kpi_callouts_and_conditional_formatting(tmp_path):
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    sheet = workbook["Data"]
    xlsx_charts.add_kpi_callouts(sheet, [
        {"cell": "F2", "label": "Revenue FY2026E", "value": 145.0, "format": "#,##0.0"},
        {"cell": "F5", "label": "Growth", "value": 0.2, "format": "0.0%"},
        {"cell": "F8", "label": "Margin", "value": 0.4, "format": "0.0%"},
    ])
    xlsx_charts.add_conditional_formatting(sheet, "G2:G10", "scale")
    out = tmp_path / "figures.xlsx"
    workbook.save(out)
    reopened = openpyxl.load_workbook(out)
    assert reopened["Data"]["F3"].value == 145.0
    assert reopened["Data"]["F3"].font.size == 20
    assert reopened["Data"]["F6"].value == 0.2
    assert reopened["Data"].conditional_formatting


def test_waterfall_is_stacked_with_hidden_base(tmp_path):
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    chart = xlsx_charts.build_chart(workbook, _definition("waterfall"))
    assert len(chart.series) == 2
    assert "Chart Data (waterfall)" in workbook.sheetnames
    assert workbook["Chart Data (waterfall)"].sheet_state == "hidden"


def test_chart_qa_flags_empty_constant_and_missing_source(tmp_path):
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    empty = xlsx_charts.validate_chart(workbook, _definition("line", data_range="'Data'!$Z$1:$Z$4"))
    assert any("empty" in issue for issue in empty)
    constant_sheet = workbook["Data"]
    for row in range(2, 5):
        constant_sheet[f"E{row}"] = 5
    constant = xlsx_charts.validate_chart(workbook, _definition("line", data_range="'Data'!$E$1:$E$4"))
    assert any("constant" in issue for issue in constant)
    no_source = xlsx_charts.validate_chart(workbook, _definition("line", source=""))
    assert any("no source" in issue for issue in no_source)


def test_chart_gate_names_the_chart_and_range(tmp_path):
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    definitions = [_definition("line", id="bad-empty", data_range="'Data'!$Z$1:$Z$4")]
    report = {"issues": xlsx_charts.validate_chart(workbook, definitions[0])}
    result = gate_chart(definitions, report)
    assert result.status == "fail"
    assert any("bad-empty" in finding for finding in result.findings)


def test_chart_reproducible_from_spec(tmp_path):
    from office.xlsx_build import build_workbook

    first = build_workbook(spec_path=FIXTURES / "dcf.json", out_path=tmp_path / "a.xlsx")
    second = build_workbook(spec_path=FIXTURES / "dcf.json", out_path=tmp_path / "b.xlsx")
    with zipfile.ZipFile(first["artifact"]) as a, zipfile.ZipFile(second["artifact"]) as b:
        import re

        pattern = re.compile(r"xl/charts/chart\d+\.xml$")
        charts_a = sorted(name for name in a.namelist() if pattern.match(name))
        charts_b = sorted(name for name in b.namelist() if pattern.match(name))
        assert len(charts_a) == 6
        assert charts_a == charts_b
        for name in charts_a:
            assert a.read(name) == b.read(name), name


@pytest.mark.parametrize(
    "fixture,kind,data_range,source,expected",
    [
        ("empty-series.xlsx", "line", "'Data'!$B$1:$B$4", "Sample 10-K", "empty"),
        ("constant-series.xlsx", "line", "'Data'!$B$1:$B$4", "Sample 10-K", "constant"),
        ("wrong-orientation.xlsx", "column", "'Data'!$A$1:$E$1", "Sample 10-K", "orientation"),
        ("missing-source.xlsx", "line", "'Data'!$B$1:$B$4", "", "no source"),
    ],
)
def test_negative_chart_fixtures(fixture, kind, data_range, source, expected):
    workbook = openpyxl.load_workbook(NEGATIVE / fixture)
    definition = _definition(kind, data_range=data_range, source=source, series=[])
    issues = xlsx_charts.validate_chart(workbook, definition)
    assert any(expected in issue for issue in issues), issues


def test_gate_x_charts_record(tmp_path):
    from office.xlsx_build import build_workbook
    from office import manifest as mf

    result = build_workbook(spec_path=FIXTURES / "dcf.json", out_path=tmp_path / "dcf.xlsx")
    with zipfile.ZipFile(result["artifact"]) as archive:
        charts = [name for name in archive.namelist() if name.startswith("xl/charts/chart")]
    record = {
        "gate": "X-charts",
        "charts": len(charts),
        "chart_gate": result["gates"].get("chart"),
        "manifest_ok": mf.verify_manifest(Path(result["artifact"]))["ok"],
    }
    out = Path(__file__).resolve().parent / "fixtures" / "office" / "gates" / "gate-x-charts.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    assert len(charts) == 6
    assert record["chart_gate"] == "pass"
    assert record["manifest_ok"] is True


def test_charts_get_a_chart_sheet_when_the_spec_has_none(tmp_path):
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    spec = {"sheets": [{"name": "Data", "role": "statement", "rows": []}], "charts": [_definition("line")]}
    xlsx_charts.add_charts(workbook, spec)
    assert "Charts" in workbook.sheetnames
    assert workbook["Charts"]._charts


@pytest.mark.parametrize("kind", ["line", "column", "pie"])
def test_chart_categories_default_to_the_label_column(tmp_path, kind):
    """A chart with yearly labels in column A must not use its value range as categories."""
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    spec = {"sheets": [{"name": "Data", "role": "statement", "rows": []}], "charts": [_definition(kind)]}
    xlsx_charts.add_charts(workbook, spec)
    out = tmp_path / f"categories-{kind}.xlsx"
    workbook.save(out)
    chart_ns = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
    with zipfile.ZipFile(out) as archive:
        root = etree.fromstring(archive.read("xl/charts/chart1.xml"))
    category = root.find(f".//{chart_ns}cat")
    formula = category.find(f".//{chart_ns}f")
    assert formula is not None
    assert formula.text == "'Data'!$A$2:$A$4"


def test_pinned_axis_ids_and_cross_references_are_consistent(tmp_path):
    """Excel repairs a chart whose crossAx points at an axis id that does not exist."""
    workbook = openpyxl.load_workbook(_workbook(tmp_path))
    combo = _definition(
        "combo",
        id="combo-chart",
        data_range="'Data'!$B$1:$C$4",
        series=[
            {"name": "Revenue", "range": "'Data'!$B$2:$B$4"},
            {"name": "Margin", "range": "'Data'!$C$2:$C$4", "chart_type": "line"},
        ],
    )
    spec = {"sheets": [{"name": "Data", "role": "statement", "rows": []}], "charts": [_definition("line"), combo]}
    xlsx_charts.add_charts(workbook, spec)
    out = tmp_path / "charts.xlsx"
    workbook.save(out)
    chart_ns = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
    drawing_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    with zipfile.ZipFile(out) as archive:
        parts = [name for name in archive.namelist() if name.startswith("xl/charts/chart")]
        assert len(parts) == 2
        seen_colors = 0
        for part in parts:
            root = etree.fromstring(archive.read(part))
            axis_ids: list[str] = []
            cross_ids: list[str] = []
            for tag in ("catAx", "valAx", "dateAx", "serAx"):
                for axis in root.iter(chart_ns + tag):
                    axis_ids.append(axis.find(chart_ns + "axId").get("val"))
                    cross_ids.append(axis.find(chart_ns + "crossAx").get("val"))
            assert len(axis_ids) == len(set(axis_ids)), f"{part}: duplicate axis ids {axis_ids}"
            for cross in cross_ids:
                assert cross in axis_ids, f"{part}: crossAx {cross} is not a declared axis in {axis_ids}"
            for chart_tag in ("barChart", "lineChart", "scatterChart", "areaChart", "pieChart", "doughnutChart"):
                for plot in root.iter(chart_ns + chart_tag):
                    for ax_id in plot.findall(chart_ns + "axId"):
                        assert ax_id.get("val") in axis_ids, f"{part}: plot references unknown axis {ax_id.get('val')}"
            # DrawingML srgbClr is RRGGBB; an 8-digit ARGB value makes Excel repair the workbook.
            for color in root.iter(drawing_ns + "srgbClr"):
                seen_colors += 1
                assert re.fullmatch(r"[0-9A-Fa-f]{6}", color.get("val") or ""), f"{part}: bad chart colour {color.get('val')}"
        assert seen_colors >= 2
