"""Deck refresh and model sync with a complete change list (FR-085–FR-092)."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import openpyxl
import pytest
from pptx import Presentation

from office import manifest as mf, pptx_build, pptx_check, pptx_refresh
from office.paths import GateError

pytestmark = pytest.mark.office

DECKS = Path(__file__).resolve().parent / "fixtures" / "office" / "decks"
PLANS = Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans"
WORKBOOKS = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks"
MODEL = WORKBOOKS / "deck-model.xlsx"


def _mapping(tmp_path: Path, **overrides) -> Path:
    payload = {
        "changes": [
            {"find": 485_000_000, "replace": 500_000_000},
            {"find": 485, "replace": 500},
        ],
        "standard": {"suffix": "M", "decimals": 0, "currency": "$"},
        "derived": [],
    }
    payload.update(overrides)
    path = tmp_path / "mapping.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _neutral_title_plan(tmp_path: Path) -> Path:
    """A pitch plan whose revenue action title does not hardcode the synced figure."""
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    for slide in spec["slides"]:
        if slide["slide_index"] == 4:
            slide["title"] = "Revenue compounds 8% through FY2026E"
    path = tmp_path / "pitch-neutral-title.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def test_plan_lists_every_variant(tmp_path):
    plan = pptx_refresh.plan_refresh(DECKS / "seed-variants.pptx", json.loads(_mapping(tmp_path).read_text()))
    olds = {item["old"] for item in plan}
    assert len(plan) >= 10
    assert "$485M" in olds
    assert "$485.0 m" in olds
    assert "$0.485B" in olds
    assert "$485,000,000" in olds


def test_without_approval_nothing_is_written(tmp_path):
    out = tmp_path / "refreshed.pptx"
    result = pptx_refresh.refresh_deck(
        path=DECKS / "seed-variants.pptx",
        mapping_path=_mapping(tmp_path),
        out_path=out,
    )
    assert result["applied"] is False
    assert not out.exists()


def test_approved_refresh_updates_all_variants_and_leaves_unmapped(tmp_path):
    source_hash = hashlib.sha256((DECKS / "seed-variants.pptx").read_bytes()).hexdigest()
    out = tmp_path / "refreshed.pptx"
    mapping = _mapping(tmp_path)
    result = pptx_refresh.refresh_deck(path=DECKS / "seed-variants.pptx", mapping_path=mapping, out_path=out, approve=True)
    assert result["applied"] is True
    assert hashlib.sha256((DECKS / "seed-variants.pptx").read_bytes()).hexdigest() == source_hash

    presentation = Presentation(out)
    texts = " ".join(
        run.text
        for slide in presentation.slides
        for shape in slide.shapes
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame
        for paragraph in shape.text_frame.paragraphs
        for run in paragraph.runs
    )
    assert "485" not in texts
    assert "$20M" in texts  # unmapped control
    assert "$500M" in texts

    qc = pptx_check.check_deck(out)
    assert qc["numbers"] == [], qc["numbers"]
    assert result["derived_issues"] == []


def test_derived_metric_left_stale_is_a_finding(tmp_path):
    mapping = _mapping(tmp_path, derived=[{"figure": "growth", "action": "leave"}])
    result = pptx_refresh.refresh_deck(
        path=DECKS / "seed-variants.pptx",
        mapping_path=mapping,
        out_path=tmp_path / "left.pptx",
        approve=True,
    )
    assert any("left stale" in issue for issue in result["derived_issues"])
    assert any("left stale" in issue for issue in result["qc"]["numbers"] + result["derived_issues"])


def test_manifest_records_change_set(tmp_path):
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=MODEL)
    mapping = tmp_path / "m.json"
    mapping.write_text(json.dumps({"changes": [{"find": 540.0, "replace": 560.0}], "standard": {"suffix": "", "decimals": 1}}), encoding="utf-8")
    out = tmp_path / "refreshed.pptx"
    result = pptx_refresh.refresh_deck(path=Path(deck["artifact"]), mapping_path=mapping, out_path=out, approve=True)
    manifest = mf.load_manifest(out)
    assert manifest["applied_change_set"] == result["plan"]
    assert mf.verify_manifest(out, model_path=MODEL)["ok"] is True


def test_sync_plan_is_stale_when_model_changes(tmp_path):
    model = tmp_path / "deck-model.xlsx"
    shutil.copyfile(MODEL, model)
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=model)
    deck_path = Path(deck["artifact"])

    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()

    plan = pptx_refresh.plan_sync(deck_path, model)
    assert plan["stale"] is True
    assert any(item["binding"] == "b-rev" and item["new"] == 520.0 for item in plan["plan"])
    assert pptx_refresh.is_current(deck_path, model) is False
    assert mf.verify_manifest(deck_path, model_path=model)["stale"]


def test_sync_requires_approval_and_updates_hash(tmp_path):
    model = tmp_path / "deck-model.xlsx"
    shutil.copyfile(MODEL, model)
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=model)
    deck_path = Path(deck["artifact"])
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()

    preview = pptx_refresh.sync_deck(deck=deck_path, model=model)
    assert preview["applied"] is False
    assert preview["stale"] is True

    out = tmp_path / "deck-synced.pptx"
    applied = pptx_refresh.sync_deck(deck=deck_path, model=model, approve=True, out_path=out)
    assert applied["applied"] is True
    assert pptx_refresh.is_current(out, model) is True
    presentation = Presentation(out)
    texts = " ".join(
        cell.text
        for slide in presentation.slides
        for shape in slide.shapes
        if getattr(shape, "has_table", False) and shape.has_table
        for row in shape.table.rows
        for cell in row.cells
    )
    assert "520" in texts
    assert mf.verify_manifest(out, model_path=model)["ok"] is True


def test_gate_q_record(tmp_path):
    mapping = _mapping(tmp_path)
    out = tmp_path / "refreshed.pptx"
    result = pptx_refresh.refresh_deck(
        path=DECKS / "seed-variants.pptx", mapping_path=mapping, out_path=out, approve=True
    )
    from office.pptx_check import structural_report

    record = {
        "gate": "Q",
        "occurrences_planned": len(result["plan"]),
        "applied": result["applied"],
        "number_consistency": result["qc"]["gates"].get("number-consistency"),
        "visual_render": result["qc"]["gates"].get("visual-render"),
        "design_conformance": result["qc"]["gates"].get("design-conformance"),
        "structure_ok": structural_report(out)["ok"],
        "derived_issues": result["derived_issues"],
    }
    out_path = Path(__file__).resolve().parent / "fixtures" / "office" / "gates" / "gate-q-refresh.json"
    out_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    assert record["number_consistency"] == "pass"
    assert mf.verify_manifest(out)["ok"] is True
    assert record["structure_ok"] is True


def test_refresh_persists_render_evidence_and_updates_manifest(tmp_path):
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=MODEL)
    mapping = tmp_path / "m.json"
    mapping.write_text(json.dumps({"changes": [{"find": 540, "replace": 560}], "standard": {"suffix": "", "decimals": 1}}), encoding="utf-8")
    out = tmp_path / "refreshed.pptx"
    pptx_refresh.refresh_deck(path=Path(deck["artifact"]), mapping_path=mapping, out_path=out, approve=True)
    manifest = mf.load_manifest(out)
    pngs = manifest["render"]["pngs"]
    assert pngs and all(Path(png).is_file() for png in pngs)
    assert manifest["deck_hash"] == mf.sha256_file(out)


def test_refresh_updates_the_bindings_sidecar(tmp_path):
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=MODEL)
    mapping = tmp_path / "m.json"
    mapping.write_text(json.dumps({"changes": [{"find": 540, "replace": 560}], "standard": {"suffix": "", "decimals": 1}}), encoding="utf-8")
    out = tmp_path / "refreshed.pptx"
    pptx_refresh.refresh_deck(path=Path(deck["artifact"]), mapping_path=mapping, out_path=out, approve=True)
    payload = pptx_refresh.load_bindings(out)
    binding = next(item for item in payload["bindings"] if item["id"] == "b-rev")
    assert binding["expected_value"] == 560.0


def test_sync_persists_render_evidence(tmp_path):
    model = tmp_path / "deck-model.xlsx"
    shutil.copyfile(MODEL, model)
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=model)
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()
    out = tmp_path / "synced.pptx"
    pptx_refresh.sync_deck(deck=Path(deck["artifact"]), model=model, approve=True, out_path=out)
    manifest = mf.load_manifest(out)
    assert manifest["render"]["pngs"] and all(Path(p).is_file() for p in manifest["render"]["pngs"])


def test_refresh_without_a_manifest_writes_one(tmp_path):
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=MODEL)
    source = tmp_path / "no-manifest.pptx"
    shutil.copyfile(deck["artifact"], source)
    mapping = tmp_path / "m.json"
    mapping.write_text(json.dumps({"changes": [{"find": 540, "replace": 560}], "standard": {"suffix": "", "decimals": 1}}), encoding="utf-8")
    out = tmp_path / "refreshed.pptx"
    pptx_refresh.refresh_deck(path=source, mapping_path=mapping, out_path=out, approve=True)
    assert (tmp_path / "refreshed.pptx.manifest.json").is_file()
    assert mf.verify_manifest(out)["ok"] is True


def test_sync_without_a_manifest_writes_one(tmp_path):
    model = tmp_path / "deck-model.xlsx"
    shutil.copyfile(MODEL, model)
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=model)
    source = tmp_path / "no-manifest.pptx"
    shutil.copyfile(deck["artifact"], source)
    shutil.copyfile(pptx_refresh.bindings_path(Path(deck["artifact"])), pptx_refresh.bindings_path(source))
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()
    out = tmp_path / "synced.pptx"
    pptx_refresh.sync_deck(deck=source, model=model, approve=True, out_path=out)
    assert (tmp_path / "synced.pptx.manifest.json").is_file()
    assert mf.verify_manifest(out)["ok"] is True


def _bad_qc() -> dict:
    return {
        "ok": False,
        "issues": ["language: seeded"],
        "numbers": [],
        "design": [],
        "gates": {
            "number-consistency": "pass",
            "language": "fail",
            "date": "pass",
            "source": "pass",
            "traceability": "pass",
            "design-conformance": "pass",
            "visual-render": "pass",
        },
    }


def test_refresh_refuses_a_qc_regression(tmp_path, monkeypatch):
    monkeypatch.setattr(pptx_refresh.pptx_check, "check_deck", lambda *args, **kwargs: _bad_qc())
    out = tmp_path / "refreshed.pptx"
    with pytest.raises(GateError, match="language"):
        pptx_refresh.refresh_deck(
            path=DECKS / "seed-variants.pptx",
            mapping_path=_mapping(tmp_path),
            out_path=out,
            approve=True,
        )
    assert not out.exists()


def test_sync_refuses_a_qc_regression(tmp_path, monkeypatch):
    model = tmp_path / "deck-model.xlsx"
    shutil.copyfile(MODEL, model)
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=model)
    deck_path = Path(deck["artifact"])
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()

    monkeypatch.setattr(pptx_refresh.pptx_check, "check_deck", lambda *args, **kwargs: _bad_qc())
    out = tmp_path / "deck-synced.pptx"
    with pytest.raises(GateError, match="language"):
        pptx_refresh.sync_deck(deck=deck_path, model=model, approve=True, out_path=out)
    assert not out.exists()


def test_replacement_preserves_surrounding_whitespace():
    text, applied = pptx_refresh._replace_in_text(
        "Revenue rises from 540 to 560",
        [{"find": 540.0, "replace": 570.0}],
        {"suffix": "", "decimals": 0},
    )
    assert "570 to" in text
    assert applied == [("540 ", "570 ")]
