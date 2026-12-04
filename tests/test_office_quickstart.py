"""The 14 quickstart scenarios, including degraded modes."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from office import (
    deps,
    manifest as mf,
    office_profiles,
    pptx_build,
    pptx_refresh,
    template_ingest,
    xlsx_audit,
    xlsx_build,
    xlsx_edit,
    xlsx_index,
)
from office.paths import DependencyError, GateError

pytestmark = [pytest.mark.office, pytest.mark.acceptance]

KIT = Path(__file__).resolve().parents[1]
WORKBOOKS = KIT / "tests" / "fixtures" / "office" / "workbooks"
PLANS = KIT / "tests" / "fixtures" / "office" / "slide-plans" / "pitch-12.json"
DECK_MODEL = WORKBOOKS / "deck-model.xlsx"


def test_scenario_1_dependency_probe():
    report = deps.probe()
    assert "missing" in report and "remediation" in report


def test_scenario_2_build_and_verify_workbook(tmp_path):
    result = xlsx_build.build_workbook(spec_path=WORKBOOKS / "3-statement.json", out_path=tmp_path / "model.xlsx")
    assert result["ok"] is True
    assert mf.verify_manifest(tmp_path / "model.xlsx")["ok"] is True


def test_scenario_3_audit_workbook(tmp_path):
    result = xlsx_build.build_workbook(spec_path=WORKBOOKS / "3-statement.json", out_path=tmp_path / "model.xlsx")
    audit = xlsx_audit.audit_workbook(Path(result["artifact"]))
    assert audit["summary"]["critical"] == 0


def test_scenario_4_build_dcf_with_charts(tmp_path):
    result = xlsx_build.build_workbook(spec_path=WORKBOOKS / "dcf.json", out_path=tmp_path / "dcf.xlsx")
    assert result["gates"]["chart"] == "pass"


def test_scenario_5_single_cell_edit(tmp_path):
    model = Path(xlsx_build.build_workbook(spec_path=WORKBOOKS / "3-statement.json", out_path=tmp_path / "model.xlsx")["artifact"])
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({"edits": [{"cell": "Inputs!B2", "value": 510.0}]}), encoding="utf-8")
    result = xlsx_edit.update_workbook(path=model, patch_path=patch, out_path=tmp_path / "edited.xlsx")
    assert result["applied"] is True


def test_scenario_6_multi_cell_checkpoint(tmp_path):
    model = Path(xlsx_build.build_workbook(spec_path=WORKBOOKS / "3-statement.json", out_path=tmp_path / "model.xlsx")["artifact"])
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({"edits": [
        {"cell": "Inputs!B2", "value": 510.0},
        {"cell": "Inputs!B3", "value": 0.09},
    ]}), encoding="utf-8")
    plan = xlsx_edit.update_workbook(path=model, patch_path=patch, out_path=tmp_path / "planned.xlsx")
    assert plan["applied"] is False
    applied = xlsx_edit.update_workbook(path=model, patch_path=patch, out_path=tmp_path / "applied.xlsx", approve=True)
    assert applied["applied"] is True


def test_scenario_7_build_native_deck(tmp_path):
    result = pptx_build.build_deck(spec_path=PLANS, out_path=tmp_path / "deck.pptx", model_path=DECK_MODEL)
    assert result["gates"]["visual-render"] == "pass"


def test_scenario_8_refresh_deck(tmp_path):
    seed = KIT / "tests" / "fixtures" / "office" / "decks" / "seed-variants.pptx"
    mapping = tmp_path / "mapping.json"
    mapping.write_text(json.dumps({
        "changes": [{"find": 485_000_000, "replace": 500_000_000}, {"find": 485, "replace": 500}],
        "standard": {"suffix": "M", "decimals": 0, "currency": "$"},
    }), encoding="utf-8")
    result = pptx_refresh.refresh_deck(path=seed, mapping_path=mapping, out_path=tmp_path / "refreshed.pptx", approve=True)
    assert result["applied"] is True


def test_scenario_9_sync_deck_with_model(tmp_path):
    import openpyxl

    model = tmp_path / "deck-model.xlsx"
    shutil.copyfile(DECK_MODEL, model)
    plan = json.loads(PLANS.read_text(encoding="utf-8"))
    for slide in plan["slides"]:
        if slide["slide_index"] == 4:
            slide["title"] = "Revenue compounds 8% through FY2026E"
    plan_path = tmp_path / "pitch-neutral-title.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    deck = pptx_build.build_deck(spec_path=plan_path, out_path=tmp_path / "deck.pptx", model_path=model)
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()
    result = pptx_refresh.sync_deck(deck=Path(deck["artifact"]), model=model, approve=True, out_path=tmp_path / "synced.pptx")
    assert result["applied"] is True


def test_scenario_10_read_model(tmp_path):
    model = Path(xlsx_build.build_workbook(spec_path=WORKBOOKS / "3-statement.json", out_path=tmp_path / "model.xlsx")["artifact"])
    index = xlsx_index.index_workbook(model)
    assert index["map"]["formula_count"] >= 2


def test_scenario_11_template_ingest():
    profile = template_ingest.ingest_pptx(KIT / "templates" / "office" / "decks" / "house-research-deck.pptx")
    assert len(profile["layouts"]) >= 5


def test_scenario_12_profiles_validate():
    result = office_profiles.validate_all()
    assert result["ok"] is True, result["errors"]


def test_scenario_13_missing_library_degrades(monkeypatch):
    monkeypatch.setattr(deps.importlib.util, "find_spec", lambda name: None if name == "openpyxl" else object())
    with pytest.raises(DependencyError) as excinfo:
        deps.require("openpyxl", "openpyxl")
    assert excinfo.value.exit_code == 2


def test_scenario_14_missing_soffice_blocks_unverified_build(tmp_path):
    with pytest.raises(GateError, match="formula-error"):
        xlsx_build.build_workbook(
            spec_path=WORKBOOKS / "3-statement.json",
            out_path=tmp_path / "unverified.xlsx",
            recalc=False,
        )
    assert not (tmp_path / "unverified.xlsx").exists()
