"""Two-pass workbook indexing, inventory, map and read budget (FR-010–FR-019)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from office import xlsx_build, xlsx_index

pytestmark = pytest.mark.office

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks"


@pytest.fixture
def built(tmp_path):
    return Path(xlsx_build.build_workbook(spec_path=FIXTURES / "3-statement.json", out_path=tmp_path / "model.xlsx")["artifact"])


def test_two_pass_formula_and_value(built):
    index = xlsx_index.index_workbook(built)
    cell = index["cells"]["Model!B3"]
    assert cell["formula"] == "=Inputs!$B$2*(1+Inputs!$B$3)"
    assert cell["value"] == 540  # FR-029: the delivered file carries recalculated values
    inputs = index["cells"]["Inputs!B2"]
    assert inputs["value"] == 500
    assert inputs["font_color"].endswith("0000FF")


def test_inventory(built):
    index = xlsx_index.index_workbook(built)
    workbook = index["workbook"]
    assert workbook["sheet_count"] == 7
    assert workbook["defined_names"] == 2
    assert workbook["macros"] is False
    sheets = {sheet["name"]: sheet for sheet in index["sheets"]}
    assert sheets["Inputs"]["role"] == "inputs"
    assert sheets["Charts"]["role"] == "chart"
    assert sheets["Checks"]["role"] == "checks"
    assert "Revenue_FY2025" in index["named_ranges"]


def test_map_inputs_formulas_outputs(built):
    index = xlsx_index.index_workbook(built)
    assert "Inputs!B2" in index["map"]["inputs"]
    assert "Model!B3" in index["map"]["formulas"]
    assert index["map"]["formula_count"] >= 2


def test_dependents_and_precedents(built):
    index = xlsx_index.index_workbook(built)
    assert "Inputs!B2" in index["precedents"]["Model!B3"]
    assert "Model!B3" in xlsx_index.dependents_of(index, "Inputs!B2")


def test_budget_truncates(built):
    index = xlsx_index.index_workbook(built, max_cells=3)
    assert index["budget"]["truncated"] is True
    assert index["budget"]["cells_read"] == 3


def test_ranges_filter(built):
    index = xlsx_index.index_workbook(built, ranges=["Inputs!A1:B3"])
    assert {sheet["name"] for sheet in index["sheets"]} == {"Inputs"}
    assert set(index["cells"]) <= {"Inputs!A1", "Inputs!B1", "Inputs!A2", "Inputs!B2", "Inputs!A3", "Inputs!B3"}


def test_read_does_not_save_source(built):
    before = hashlib.sha256(built.read_bytes()).hexdigest()
    xlsx_index.index_workbook(built)
    after = hashlib.sha256(built.read_bytes()).hexdigest()
    assert before == after


def test_source_notes_retained(tmp_path):
    fixture = json.loads((FIXTURES / "3-statement.json").read_text(encoding="utf-8"))
    artifact = Path(xlsx_build.build_workbook(spec_path=FIXTURES / "3-statement.json", out_path=tmp_path / "m.xlsx")["artifact"])
    index = xlsx_index.index_workbook(artifact)
    assert any("10-K" in note["note"] for note in index["source_notes"])


def test_unsupported_features_listed(built):
    index = xlsx_index.index_workbook(built)
    assert isinstance(xlsx_index.unsupported_features(index), list)


def test_chart_inventory(built, tmp_path):
    dcf = Path(xlsx_build.build_workbook(spec_path=FIXTURES / "dcf.json", out_path=tmp_path / "dcf.xlsx")["artifact"])
    index = xlsx_index.index_workbook(dcf)
    assert index["workbook"]["charts"] == 6


def test_charts_are_supported_not_unsupported(tmp_path):
    artifact = Path(xlsx_build.build_workbook(spec_path=FIXTURES / "dcf.json", out_path=tmp_path / "dcf.xlsx")["artifact"])
    index = xlsx_index.index_workbook(artifact)
    assert "drawing/shape" not in index["workbook"]["unsupported"]
    assert "image" not in index["workbook"]["unsupported"]


def test_index_matches_the_contract_shape(built):
    index = xlsx_index.index_workbook(built)
    assert len(index["file_hash"]) == 64
    assert index["file_metadata"]["application"]
    assert set(index["macros"]) >= {"present", "vba_preserved"}
    assert "unsupported" in index["features"]
    assert index["read_budget"]["cells_read"] == index["budget"]["cells_read"]
    sheet = next(item for item in index["sheets"] if item["name"] == "Inputs")
    assert sheet["index"] >= 1
    assert sheet["hidden"] == "visible"
    assert sheet["used_range"]
    assert set(sheet["dimensions"]) == {"rows", "columns"}
    assert next(iter(index["named_ranges"].values()))["kind"] == "defined_name"
    assert isinstance(sheet["formulas"], list)
    assert isinstance(sheet["comments"], list) and sheet["comments"]
    assert isinstance(sheet["charts"], list)
    assert isinstance(sheet["tables"], list)
    assert set(sheet["styles"]) >= {"fonts", "number_formats", "fills", "borders"}
    assert set(sheet["protection"]) >= {"sheet_protected", "workbook_protected"}
    assert sheet["merged_ranges"] == sheet["merged"]


def test_text_boxes_and_shapes_are_reported_as_unsupported(tmp_path):
    import zipfile

    artifact = Path(xlsx_build.build_workbook(spec_path=FIXTURES / "3-statement.json", out_path=tmp_path / "model.xlsx")["artifact"])
    shaped = tmp_path / "shaped.xlsx"
    drawing = (
        '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing">'
        "<xdr:sp><xdr:nvSpPr><xdr:cNvPr id=\"1\" name=\"TextBox 1\"/></xdr:nvSpPr></xdr:sp>"
        "</xdr:wsDr>"
    )
    with zipfile.ZipFile(artifact) as source, zipfile.ZipFile(shaped, "w") as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        target.writestr("xl/drawings/drawing9.xml", drawing)
    index = xlsx_index.index_workbook(shaped)
    assert "drawing/shape" in index["workbook"]["unsupported"]
