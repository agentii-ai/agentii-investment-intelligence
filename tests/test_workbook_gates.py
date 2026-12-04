"""Workbook correctness gates: survival, palette, reconciliation, audit blocking (T205)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from office import formula_survival, manifest as mf, xlsx_audit, xlsx_build, xlsx_charts, xlsx_edit
from office.paths import GateError

pytestmark = pytest.mark.office

WORKBOOKS = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks"


def _spec() -> dict:
    return json.loads((WORKBOOKS / "3-statement.json").read_text(encoding="utf-8"))


def _build(tmp_path):
    return Path(xlsx_build.build_workbook(spec_path=WORKBOOKS / "3-statement.json", out_path=tmp_path / "model.xlsx")["artifact"])


def test_formula_survival_rejects_xlookup(tmp_path):
    spec = _spec()
    spec["formula_cells"].append({"cell_ref": "Model!$B$9", "formula": "=XLOOKUP(1,Inputs!$B$2,Inputs!$B$3)", "category": "projection"})
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(GateError, match="formula-survival"):
        xlsx_build.build_workbook(spec_path=path, out_path=tmp_path / "bad.xlsx")
    assert formula_survival.formula_issues("=FILTER(A1:A3,A1:A3>0)")


def test_chart_palette_is_the_shared_token_palette():
    import openpyxl

    tokens = xlsx_charts.load_tokens()
    assert xlsx_charts.token_palette() == tokens["pptx"]["chart_palette"]
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet["A1"], sheet["B1"] = "Period", "Revenue"
    sheet["A2"], sheet["B2"] = "FY2025", 500
    sheet["A3"], sheet["B3"] = "FY2026", 540
    issues = xlsx_charts.validate_chart(
        workbook,
        {"id": "c", "title": "T", "source": "S", "data_range": "'Data'!$B$1:$B$3", "palette": ["#FF00FF"]},
    )
    assert any("undeclared chart palette" in issue for issue in issues)


def test_source_values_reconciliation(tmp_path):
    spec = _spec()
    spec["source_values"] = [{"cell_ref": "Inputs!$B$2", "value": 999, "source_id": "src-10k"}]
    path = Path(xlsx_build.build_workbook(spec_path=WORKBOOKS / "3-statement.json", out_path=tmp_path / "clean.xlsx")["artifact"])
    audit = xlsx_audit.audit_workbook(path, spec=spec)
    assert any(finding["rule"] == "RECONCILIATION_DIVERGENCE" for finding in audit["findings"])


def test_edit_blocks_critical_audit_findings(tmp_path, monkeypatch):
    model = _build(tmp_path)
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({"edits": [{"cell": "Inputs!B2", "value": 510}]}), encoding="utf-8")
    monkeypatch.setattr(
        xlsx_edit.xlsx_audit,
        "audit_workbook",
        lambda *args, **kwargs: {
            "ok": False,
            "summary": {"critical": 1, "important": 0, "minor": 0},
            "findings": [{"severity": "critical", "message": "seeded critical"}],
        },
    )
    with pytest.raises(GateError, match="critical audit"):
        xlsx_edit.update_workbook(path=model, patch_path=patch, out_path=tmp_path / "edited.xlsx")


def test_adopt_blocks_critical_audit_findings(tmp_path, monkeypatch):
    model = _build(tmp_path)
    monkeypatch.setattr(
        xlsx_build.xlsx_audit,
        "audit_workbook",
        lambda *args, **kwargs: {
            "ok": False,
            "summary": {"critical": 1, "important": 0, "minor": 0},
            "findings": [{"severity": "critical", "message": "seeded critical"}],
        },
    )
    with pytest.raises(GateError, match="critical audit"):
        xlsx_build.adopt_existing_model(model_path=model, out_path=tmp_path / "adopted.xlsx", as_of_date="2026-06-30")
    assert not (tmp_path / "adopted.xlsx").exists()


def test_adopt_refuses_a_model_with_live_formula_errors(tmp_path, monkeypatch):
    model = _build(tmp_path)
    monkeypatch.setattr(
        xlsx_build,
        "recalc_report",
        lambda path: {
            "status": "errors_found",
            "total_formulas": 2,
            "total_errors": 1,
            "not_computed": [],
            "errors": ["Model!B3=#REF!"],
        },
    )
    with pytest.raises(GateError, match="live formula errors"):
        xlsx_build.adopt_existing_model(
            model_path=model, out_path=tmp_path / "adopted.xlsx", as_of_date="2026-06-30"
        )
    assert not (tmp_path / "adopted.xlsx").exists()


def test_adopt_marks_an_unrecalculated_model_unverified(tmp_path, monkeypatch):
    model = _build(tmp_path)
    monkeypatch.setattr(
        xlsx_build,
        "recalc_report",
        lambda path: {
            "status": "not_run",
            "total_formulas": 2,
            "total_errors": 0,
            "not_computed": [],
        },
    )
    result = xlsx_build.adopt_existing_model(
        model_path=model, out_path=tmp_path / "adopted.xlsx", as_of_date="2026-06-30"
    )
    assert result["unverified"] is True
    manifest = mf.load_manifest(tmp_path / "adopted.xlsx")
    assert manifest["artifact"]["status"] == "unverified"
    assert manifest["recalc"]["status"] == "not_run"
    recalc_gate = next(gate for gate in manifest["gates"] if gate["id"] == "formula-error")
    assert recalc_gate["status"] == "warn"
    assert any("unverified" in warning for warning in manifest["warnings"])


def test_adopt_warns_when_model_values_sidecar_cannot_be_written(tmp_path, monkeypatch):
    model = _build(tmp_path)
    monkeypatch.setattr(
        xlsx_build,
        "recalc_report",
        lambda path: {"status": "success", "total_formulas": 0, "total_errors": 0, "not_computed": []},
    )

    def fail(*_args, **_kwargs):
        raise OSError("sidecar path unavailable")

    monkeypatch.setattr(xlsx_build.model_values, "write_values", fail)
    result = xlsx_build.adopt_existing_model(
        model_path=model, out_path=tmp_path / "adopted.xlsx", as_of_date="2026-06-30"
    )
    assert result["unverified"] is False
    assert any("model values sidecar not written" in warning for warning in result["warnings"])
    manifest = mf.load_manifest(tmp_path / "adopted.xlsx")
    assert any("model values sidecar not written" in warning for warning in manifest["warnings"])


def test_edit_preserves_existing_cell_conventions(tmp_path):
    model = _build(tmp_path)
    before = __import__("openpyxl").load_workbook(model)
    number_format = before["Inputs"]["B2"].number_format
    font_name = before["Inputs"]["B2"].font.name
    before.close()
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({"edits": [{"cell": "Inputs!B2", "value": 510}]}), encoding="utf-8")
    result = xlsx_edit.update_workbook(path=model, patch_path=patch, out_path=tmp_path / "edited.xlsx")
    assert result["applied"] is True
    after = __import__("openpyxl").load_workbook(tmp_path / "edited.xlsx")
    assert after["Inputs"]["B2"].value == 510
    assert after["Inputs"]["B2"].number_format == number_format
    assert after["Inputs"]["B2"].font.name == font_name
    after.close()
