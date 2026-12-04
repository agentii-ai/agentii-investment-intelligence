"""Workbook construction: spec validation, sheets, formulas, checks, notes (FR-020–FR-039)."""
from __future__ import annotations

import copy
import json
import zipfile
from pathlib import Path

import openpyxl
import pytest

from office import xlsx_build
from office.paths import GateError, UsageError

pytestmark = pytest.mark.office

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks"


def _write(tmp: Path, spec: dict, name: str = "spec.json") -> Path:
    path = tmp / name
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def test_build_three_statement(tmp_path, sample_workbook_spec):
    spec_path = _write(tmp_path, sample_workbook_spec)
    out = tmp_path / "out" / "SMPL-model.xlsx"
    result = xlsx_build.build_workbook(spec_path=spec_path, out_path=out)
    assert result["ok"] is True
    assert out.is_file()
    workbook = openpyxl.load_workbook(out)
    assert {"Cover", "Inputs", "Model", "Checks", "Sources", "Audit"} <= set(workbook.sheetnames)
    assert workbook["Model"]["B3"].value == "=Inputs!$B$2*(1+Inputs!$B$3)"
    assert workbook["Inputs"]["B2"].value == 500
    assert "Revenue_FY2025" in workbook.defined_names
    assert workbook["Checks"]["E2"].value.startswith("=IF(")
    assert "Revenue build" in [workbook["Audit"][f"A{row}"].value for row in range(1, 10)]
    workbook.close()


def test_workbook_schema_accepts_explicit_chart_categories(tmp_path):
    """A valid spec can override the label-column default with an explicit categories range."""
    spec = json.loads((FIXTURES / "3-statement.json").read_text(encoding="utf-8"))
    spec["charts"][0]["categories"] = "'Charts'!$A$2:$A$4"
    path = _write(tmp_path, spec)
    loaded = xlsx_build.load_spec(path)
    assert loaded["charts"][0]["categories"] == "'Charts'!$A$2:$A$4"


def test_workbook_has_no_excel_repair_number_format(tmp_path, sample_workbook_spec):
    """Excel 16.95 prompts to repair a workbook whose styles use the pseudo-format BOOLEAN."""
    spec_path = _write(tmp_path, sample_workbook_spec)
    out = tmp_path / "out" / "SMPL-model.xlsx"
    assert xlsx_build.build_workbook(spec_path=spec_path, out_path=out)["ok"] is True
    with zipfile.ZipFile(out) as archive:
        styles = archive.read("xl/styles.xml").decode("utf-8")
    assert 'formatCode="BOOLEAN"' not in styles
    workbook = openpyxl.load_workbook(out)
    assert workbook["Checks"]["C2"].value is True
    assert workbook["Checks"]["C2"].number_format == "General"
    workbook.close()


def test_input_source_note_and_colour(tmp_path, sample_workbook_spec):
    out = tmp_path / "model.xlsx"
    xlsx_build.build_workbook(spec_path=_write(tmp_path, sample_workbook_spec), out_path=out)
    workbook = openpyxl.load_workbook(out)
    cell = workbook["Inputs"]["B2"]
    assert cell.font.color.rgb.endswith("0000FF")
    assert "10-K" in cell.comment.text
    assert "verified" in cell.comment.text
    formula_cell = workbook["Model"]["B3"]
    assert formula_cell.font.color.rgb.endswith("008000")  # cross-sheet reference
    workbook.close()


def test_manifest_and_summary_written(tmp_path, sample_workbook_spec):
    out = tmp_path / "model.xlsx"
    result = xlsx_build.build_workbook(spec_path=_write(tmp_path, sample_workbook_spec), out_path=out)
    assert Path(result["manifest"]).is_file()
    summary = out.with_name("SMPL-3statement-summary.md")
    assert summary.is_file()
    text = summary.read_text(encoding="utf-8")
    for section in ("What was built", "Checks run", "Assumptions", "Source coverage", "Unresolved warnings", "File paths"):
        assert section in text


def test_refuses_to_overwrite(tmp_path, sample_workbook_spec):
    out = tmp_path / "model.xlsx"
    out.write_bytes(b"existing")
    with pytest.raises(UsageError, match="overwrite"):
        xlsx_build.build_workbook(spec_path=_write(tmp_path, sample_workbook_spec), out_path=out)


def test_missing_required_role_rejected(tmp_path, sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["sheets"] = [sheet for sheet in spec["sheets"] if sheet["role"] != "audit"]
    with pytest.raises(UsageError, match="required sheet roles"):
        xlsx_build.load_spec(_write(tmp_path, spec))


def test_duplicate_sheet_names_rejected(tmp_path, sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["sheets"].append({"name": "Model", "role": "calculation", "rows": [{"label": "x", "kind": "item"}]})
    with pytest.raises(UsageError, match="unique"):
        xlsx_build.load_spec(_write(tmp_path, spec))


def test_schema_violation_rejected(tmp_path, sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    del spec["source_register"]
    with pytest.raises(UsageError, match="schema violation"):
        xlsx_build.load_spec(_write(tmp_path, spec))


def test_construction_notes_not_supplied_warns(tmp_path, sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["construction_notes_status"] = "not_supplied"
    spec["construction_notes"] = [{"schedule": "model", "method": "analyst supplied", "rationale": "not supplied"}]
    out = tmp_path / "analyst.xlsx"
    result = xlsx_build.build_workbook(spec_path=_write(tmp_path, spec), out_path=out)
    assert any("not supplied" in warning for warning in result["warnings"])


def test_template_version_mismatch_refused(tmp_path, sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["template"]["version"] = "9.9.9"
    with pytest.raises(GateError, match="version mismatch"):
        xlsx_build.build_workbook(spec_path=_write(tmp_path, spec), out_path=tmp_path / "x.xlsx")


def test_as_of_leak_blocks_build(tmp_path, sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["source_register"][0]["publication_date"] = "2026-12-01"
    with pytest.raises(GateError, match="as-of"):
        xlsx_build.build_workbook(spec_path=_write(tmp_path, spec), out_path=tmp_path / "leak.xlsx")
    assert not (tmp_path / "leak.xlsx").exists()


def test_projection_literal_refused_at_spec_load(tmp_path, sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["formula_cells"][0] = {"cell_ref": "Model!$B$2", "formula": "500", "category": "projection"}
    with pytest.raises(UsageError, match="schema violation"):
        xlsx_build.load_spec(_write(tmp_path, spec))


def test_analyst_model_adopted_without_inferred_rationale(tmp_path, sample_workbook_spec):
    source = tmp_path / "clean.xlsx"
    xlsx_build.build_workbook(spec_path=_write(tmp_path, sample_workbook_spec), out_path=source)
    adopted = tmp_path / "analyst.xlsx"
    result = xlsx_build.adopt_existing_model(
        model_path=source, out_path=adopted, as_of_date="2026-06-30"
    )
    assert result["construction_notes_status"] == "not_supplied"
    assert any("not supplied" in warning for warning in result["warnings"])
    manifest = __import__("json").loads(
        (tmp_path / "analyst.xlsx.manifest.json").read_text(encoding="utf-8")
    )
    assert any("construction notes not supplied" in warning for warning in manifest["warnings"])
    workbook = openpyxl.load_workbook(adopted)
    assert workbook["Model"]["B3"].value == "=Inputs!$B$2*(1+Inputs!$B$3)"
    workbook.close()


def test_manifest_records_the_real_token_hash_and_profile(tmp_path, sample_workbook_spec):
    from office import manifest as mf

    out = tmp_path / "model.xlsx"
    xlsx_build.build_workbook(spec_path=_write(tmp_path, sample_workbook_spec), out_path=out)
    manifest = mf.load_manifest(out)
    token_file = xlsx_build.kit_root() / "templates" / "design-tokens.json"
    assert manifest["tokens"]["hash"] == mf.sha256_file(token_file)
    assert manifest["profile"]["id"] == "models-and-pitches"


def test_token_change_makes_the_workbook_stale(tmp_path, sample_workbook_spec):
    from office import manifest as mf

    out = tmp_path / "model.xlsx"
    xlsx_build.build_workbook(spec_path=_write(tmp_path, sample_workbook_spec), out_path=out)
    token_file = tmp_path / "design-tokens.json"
    token_file.write_text('{"version": "9.9.9"}', encoding="utf-8")
    result = mf.verify_manifest(out, tokens_path=token_file)
    assert result["stale"] == ["tokens"]


def test_delivered_workbook_carries_recalculated_values(tmp_path):
    """FR-029: the delivered file, not only the verification copy, is recalculated."""
    result = xlsx_build.build_workbook(spec_path=FIXTURES / "dcf.json", out_path=tmp_path / "dcf.xlsx")
    assert result["recalc"]["not_computed"] == []
    formulas = openpyxl.load_workbook(result["artifact"], data_only=False)
    values = openpyxl.load_workbook(result["artifact"], data_only=True)
    missing = []
    for worksheet in formulas.worksheets:
        for row in worksheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    if values[worksheet.title][cell.coordinate].value is None:
                        missing.append(f"{worksheet.title}!{cell.coordinate}")
    formulas.close()
    values.close()
    assert missing == []
    delivered = openpyxl.load_workbook(result["artifact"], data_only=True)
    assert delivered["Valuation"]["B2"].value == 100
    delivered.close()
