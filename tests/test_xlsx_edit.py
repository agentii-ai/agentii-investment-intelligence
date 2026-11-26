"""Preservation-first edits and the edit checkpoint (FR-010–FR-019, FR-060–FR-069)."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import openpyxl
import pytest

from office import manifest as mf, xlsx_build, xlsx_edit
from office.paths import StaleError, UsageError

pytestmark = pytest.mark.office

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks"


def _patch(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "patch.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


@pytest.fixture
def dcf(tmp_path):
    return Path(xlsx_build.build_workbook(spec_path=FIXTURES / "dcf.json", out_path=tmp_path / "dcf.xlsx")["artifact"])


def test_single_cell_edit_applies_directly(dcf, tmp_path):
    source_hash = hashlib.sha256(dcf.read_bytes()).hexdigest()
    patch = _patch(tmp_path, {"edits": [{"cell": "Inputs!B2", "value": 125.0}]})
    out = tmp_path / "edited.xlsx"
    result = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=out)
    assert result["applied"] is True
    assert result["kind"] == "single_cell"
    assert hashlib.sha256(dcf.read_bytes()).hexdigest() == source_hash
    workbook = openpyxl.load_workbook(out, data_only=False)
    assert workbook["Inputs"]["B2"].value == 125.0
    assert workbook["Valuation"]["B2"].value == "=Inputs!$B$2"
    workbook.close()
    assert result["receipt"]["reopen_ok"] is True
    assert "charts" in result["receipt"]["preserved"]


def test_edit_recalculates_dependent_cached_values(dcf, tmp_path):
    patch = _patch(tmp_path, {"edits": [{"cell": "Inputs!B2", "value": 125.0}]})
    out = tmp_path / "edited-values.xlsx"
    result = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=out)
    assert result["applied"] is True
    values = openpyxl.load_workbook(out, data_only=True)
    assert values["Inputs"]["B2"].value == 125.0
    assert values["Valuation"]["B2"].value == 125.0
    assert values["Valuation"]["B5"].value == pytest.approx(125.0 * values["Valuation"]["B4"].value)
    values.close()


def test_multi_cell_requires_approval(dcf, tmp_path):
    patch = _patch(tmp_path, {"edits": [
        {"cell": "Inputs!B2", "value": 125.0},
        {"cell": "Inputs!B3", "value": 0.10},
    ]})
    out = tmp_path / "planned.xlsx"
    result = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=out)
    assert result["applied"] is False
    assert result["kind"] == "multi_cell"
    assert len(result["plan"]) == 2
    assert not out.exists()

    applied = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=out, approve=True)
    assert applied["applied"] is True
    assert out.exists()


def test_formula_edit_requires_approval(dcf, tmp_path):
    patch = _patch(tmp_path, {"edits": [{"cell": "DCF!B2", "formula": "=Inputs!$B$2*1.1"}]})
    result = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=tmp_path / "f.xlsx")
    assert result["applied"] is False
    assert result["kind"] == "formula"


def test_scenario_edit_requires_approval(dcf, tmp_path):
    patch = _patch(tmp_path, {"scenario": "bull", "edits": [{"cell": "Inputs!B2", "value": 150.0}]})
    result = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=tmp_path / "s.xlsx")
    assert result["applied"] is False
    assert result["kind"] == "scenario"


def test_in_place_single_cell_edits_the_source(dcf, tmp_path):
    before = hashlib.sha256(dcf.read_bytes()).hexdigest()
    patch = _patch(tmp_path, {"edits": [{"cell": "Inputs!B2", "value": 1.0}]})
    result = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=dcf, in_place=True)
    assert result["applied"] is True
    assert hashlib.sha256(dcf.read_bytes()).hexdigest() != before


def test_external_change_is_detected(dcf, tmp_path):
    patch = _patch(tmp_path, {"edits": [{"cell": "Inputs!B2", "value": 1.0}]})
    with pytest.raises(StaleError):
        xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=tmp_path / "x.xlsx", expected_hash="sha256:" + "0" * 64)


def test_preservation_detects_dropped_chart(dcf, tmp_path):
    import zipfile

    stripped = tmp_path / "stripped.xlsx"
    with zipfile.ZipFile(dcf) as source, zipfile.ZipFile(stripped, "w") as target:
        for name in source.namelist():
            if name.startswith("xl/charts/chart"):
                continue
            target.writestr(name, source.read(name))
    receipt = xlsx_edit.preserve_features(dcf, stripped)
    assert any(item["feature"] == "charts" for item in receipt["dropped"])


def test_manifest_records_applied_change_set(dcf, tmp_path):
    patch = _patch(tmp_path, {"edits": [{"cell": "Inputs!B2", "value": 130.0}]})
    out = tmp_path / "changed.xlsx"
    xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=out)
    manifest = mf.load_manifest(out)
    assert manifest["applied_change_set"][0]["cell"] == "Inputs!B2"
    assert mf.verify_manifest(out)["ok"] is True


def test_xlsm_macro_payload_preserved(tmp_path):
    import zipfile

    base = Path(xlsx_build.build_workbook(spec_path=FIXTURES / "3-statement.json", out_path=tmp_path / "base.xlsx")["artifact"])
    xlsm = tmp_path / "unused.xlsm"
    out = tmp_path / "edited.xlsm"
    with zipfile.ZipFile(base) as source, zipfile.ZipFile(xlsm, "w") as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        target.writestr("xl/vbaProject.bin", b"fake-vba-project")
    xlsx_edit._apply_direct_edits(
        xlsm,
        out,
        [{"cell": "Inputs!B2", "value": 510.0}],
    )
    assert xlsx_edit.preserve_features(xlsm, out)["reopen_ok"] is True
    with zipfile.ZipFile(out) as archive:
        assert "xl/vbaProject.bin" in archive.namelist()
    workbook = openpyxl.load_workbook(out)
    assert workbook["Inputs"]["B2"].value == 510.0
    workbook.close()


def test_unsupported_features_are_listed(dcf, tmp_path):
    patch = _patch(tmp_path, {"edits": [{"cell": "Inputs!B2", "value": 111.0}]})
    result = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=tmp_path / "u.xlsx")
    assert isinstance(result["receipt"]["unsupported"], list)


def test_receipt_covers_conditional_formats_and_validations(dcf, tmp_path):
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    workbook = openpyxl.load_workbook(dcf)
    sheet = workbook["Dashboard"]
    sheet.conditional_formatting.add(
        "B3:B5", CellIsRule(operator="greaterThan", formula=["0"], fill=PatternFill(fill_type="solid", start_color="FFC6EFCE", end_color="FFC6EFCE"))
    )
    validation = DataValidation(type="list", formula1='"Base,Bull,Bear"', allow_blank=False)
    sheet.add_data_validation(validation)
    validation.add("D3")
    workbook.save(dcf)
    workbook.close()

    patch = _patch(tmp_path, {"edits": [{"cell": "Inputs!B2", "value": 130.0}]})
    result = xlsx_edit.update_workbook(path=dcf, patch_path=patch, out_path=tmp_path / "cf.xlsx")
    receipt = result["receipt"]
    assert receipt["before"]["conditional_formats"] >= 1
    assert receipt["after"]["conditional_formats"] >= 1
    assert receipt["before"]["validations"] >= 1
    assert "conditional_formats" in receipt["preserved"]
    assert "validations" in receipt["preserved"]
