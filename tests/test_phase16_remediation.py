"""Regression tests for the 2026-12-05 analyze findings (Phase 16 remediation)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import openpyxl
import pytest
from pptx import Presentation

from office import manifest as mf, office_gates as og, pitch_argument, pptx_build, pptx_check, xlsx_build
from office.benchmark import checks as ck, runner, scoring

pytestmark = pytest.mark.office

FIX = Path(__file__).resolve().parent / "fixtures" / "office"
PLANS = FIX / "slide-plans"
MODEL = FIX / "workbooks" / "deck-model.xlsx"
VALUE_BRIDGE = FIX / "workbooks" / "value-bridge.json"


def _content(index: int, archetype: str, **extra) -> dict:
    slide = {
        "slide_index": index,
        "kind": "content",
        "layout_name": "content",
        "title": f"{archetype} page",
        "message": f"{archetype} message",
        "section": "case",
        "archetype": archetype,
        "exhibit_ref": f"exhibit-{index}",
        "table_ids": ["t-generic"],
        "binding_refs": ["b-generic"],
        "source_footer": "Source: model",
        "trace_refs": ["Deck Data!B4"],
    }
    slide.update(extra)
    return slide


def _spec() -> dict:
    slides = [
        {"slide_index": 1, "kind": "cover", "layout_name": "title", "title": "Cover",
         "message": "Cover", "exemption": "cover"},
        _content(2, "title_thesis"),
        _content(3, "company_snapshot"),
        _content(4, "industry_context"),
        _content(5, "business_overview"),
        _content(6, "pillar", evidence_refs=["Source: model"]),
        _content(7, "pillar", evidence_refs=["Source: model"]),
        _content(8, "pillar", evidence_refs=["Source: model"]),
        _content(9, "catalyst", table_ids=["t-catalyst"], content_blocks=[
            {"type": "timeline", "observable_event": "NRC approval", "horizon": "medium"},
        ]),
        _content(10, "valuation"),
        _content(11, "risk_rebuttal", table_ids=["t-risk"]),
        _content(12, "returns_ask", table_ids=["t-ask"], ask={
            "target_price": 100.0, "upside_pct": 25.0, "horizon": "medium", "action": "buy",
        }),
        {"slide_index": 13, "kind": "disclaimer", "layout_name": "disclaimer",
         "title": "Important information", "message": "Important information", "exemption": "disclaimer"},
    ]
    return {
        "spec_version": "2.1",
        "deck_type": "pitch-deck",
        "title": "Pitch grammar fixture",
        "author": "Agentii",
        "sections": [{"id": "case", "conclusion": "The case is strong and fully evidenced."}],
        "slide_budget": {"minutes": 10, "min_slides": 8, "max_slides": 12},
        "slides": slides,
        "bindings": [],
        "source_footers": [],
        "speaker_notes": [],
        "tables": [
            {"id": "t-generic", "columns": ["Metric", "Value"], "rows": [["Revenue", 1.0]]},
            {"id": "t-catalyst", "columns": ["Event", "Horizon"], "rows": [["NRC approval", "medium"]]},
            {"id": "t-risk", "columns": ["Risk", "Rebuttal"],
             "rows": [["Input costs", "Pass-through clauses"], ["Concentration", "Contract extensions"]]},
            {"id": "t-ask", "columns": ["Target", "Upside"], "rows": [["100", "25%"]]},
        ],
    }


# ---------------------------------------------------------------------------
# Pitch argument semantics


def test_catalyst_events_are_counted_not_pages():
    spec = _spec()
    catalyst = next(slide for slide in spec["slides"] if slide.get("archetype") == "catalyst")
    catalyst["content_blocks"] = [
        {"type": "timeline", "observable_event": f"event {i}", "horizon": "medium"}
        for i in range(4)
    ]
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("catalyst" in issue and "events" in issue for issue in issues), issues


def test_every_catalyst_block_requires_event_and_horizon():
    spec = _spec()
    catalyst = next(slide for slide in spec["slides"] if slide.get("archetype") == "catalyst")
    catalyst["content_blocks"] = [
        {"type": "bullets", "observable_event": "NRC approval"},
        {"type": "bullets", "text": "no event"},
    ]
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("horizon" in issue for issue in issues), issues
    assert any("observable event" in issue for issue in issues), issues


def test_risk_slide_requires_a_concession_rebuttal_form():
    spec = _spec()
    risk = next(slide for slide in spec["slides"] if slide.get("archetype") == "risk_rebuttal")
    risk["table_ids"] = []
    risk["content_blocks"] = [{"type": "bullets", "text": "risk"}, {"type": "bullets", "text": "rebuttal"}]
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("concession" in issue.lower() for issue in issues), issues


def test_only_one_risk_page_is_allowed():
    spec = _spec()
    duplicate = copy.deepcopy(next(slide for slide in spec["slides"] if slide.get("archetype") == "risk_rebuttal"))
    duplicate["slide_index"] = 12
    spec["slides"].insert(11, duplicate)
    for index, slide in enumerate(spec["slides"], start=1):
        slide["slide_index"] = index
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("risk_rebuttal pages" in issue for issue in issues), issues


def test_singular_archetypes_are_cardinality_checked():
    spec = _spec()
    ask = next(slide for slide in spec["slides"] if slide.get("archetype") == "returns_ask")
    duplicate = copy.deepcopy(ask)
    spec["slides"].insert(11, duplicate)
    for index, slide in enumerate(spec["slides"], start=1):
        slide["slide_index"] = index
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("returns_ask pages" in issue for issue in issues), issues


def test_executive_summary_is_not_a_pitch_content_page():
    spec = _spec()
    spec["slides"].insert(2, {
        "slide_index": 3, "kind": "executive_summary", "layout_name": "executive-summary",
        "title": "Summary", "message": "Summary", "exemption": "executive_summary",
    })
    for index, slide in enumerate(spec["slides"], start=1):
        slide["slide_index"] = index
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert any("executive_summary" in issue for issue in issues), issues


def test_other_pages_require_a_justification_warning():
    spec = _spec()
    spec["slides"].insert(9, _content(10, "other"))
    for index, slide in enumerate(spec["slides"], start=1):
        slide["slide_index"] = index
    report = pitch_argument.pitch_rubric_report(spec)
    assert any("other" in warning for warning in report["warnings"]), report


# ---------------------------------------------------------------------------
# Benchmark and check-pptx wiring


def test_deck_checklist_includes_pitch_gates():
    ids = {check.id for check in ck.deck_checklist(Path("dummy.pptx"), gates={}, pitch=True)}
    assert {"pitch-skeleton", "pitch-argument", "pitch-rubric"} <= ids


def test_score_task_passes_pitch_for_pitch_tasks(tmp_path, monkeypatch):
    seen = {}

    def fake_deck_checks(path, native_chart, render_dir, pitch=False):
        seen["pitch"] = pitch
        return [ck.CheckResult("opens-without-repair", "pass")]

    monkeypatch.setattr(scoring, "_deck_checks", fake_deck_checks)
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(b"PK\x03\x04")
    scoring.score_task(
        {"id": "pitch-001", "kind": "pitch_deck", "deliverables": ["pptx"], "native_chart": False},
        [deck],
        out_dir=tmp_path,
    )
    assert seen["pitch"] is True


def test_check_deck_rejects_pitch_flag_on_non_pitch(tmp_path):
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    spec["deck_type"] = "valuation-deck"
    spec_path = tmp_path / "valuation.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    built = pptx_build.build_deck(spec_path=spec_path, out_path=tmp_path / "valuation.pptx", model_path=MODEL)
    checked = pptx_check.check_deck(built["artifact"], pitch=True)
    assert checked["gates"]["pitch-skeleton"] == "fail"


def test_check_deck_detects_spec_hash_mismatch(tmp_path):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    spec_path = tmp_path / "pitch.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    built = pptx_build.build_deck(spec_path=spec_path, out_path=tmp_path / "pitch.pptx", model_path=MODEL)
    spec["title"] = "Tampered after build"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    checked = pptx_check.check_deck(built["artifact"], pitch=True)
    assert checked["gates"]["pitch-skeleton"] == "fail"
    assert any("hash" in issue for issue in checked["issues"]), checked["issues"]


def test_legacy_pitch_check_reports_not_run(tmp_path):
    built = pptx_build.build_deck(spec_path=PLANS / "pitch-12.json", out_path=tmp_path / "legacy.pptx", model_path=MODEL)
    checked = pptx_check.check_deck(built["artifact"], pitch=True)
    assert checked["gates"]["pitch-skeleton"] == "not_run"
    assert checked["gates"]["pitch-argument"] == "not_run"


def test_check_deck_manifest_gate_detects_modified_deck(tmp_path):
    built = pptx_build.build_deck(spec_path=PLANS / "pitch-10min.json", out_path=tmp_path / "pitch.pptx", model_path=MODEL)
    deck = Path(built["artifact"])
    with deck.open("ab") as handle:
        handle.write(b"tamper")
    checked = pptx_check.check_deck(deck, pitch=False)
    assert checked["gates"]["manifest"] == "fail"


def test_multi_exhibit_requires_one_trace_per_exhibit():
    spec = _spec()
    slide = spec["slides"][5]
    slide["table_ids"] = ["t-generic", "t-catalyst"]
    slide["trace_refs"] = ["Deck Data!B4"]
    issues = pptx_build._deck_gate_report(spec, [])
    assert any("trace" in issue and "exhibit" in issue for issue in issues), issues


def test_pitch_rubric_is_persisted_in_the_manifest(tmp_path):
    built = pptx_build.build_deck(spec_path=PLANS / "pitch-10min.json", out_path=tmp_path / "pitch.pptx", model_path=MODEL)
    manifest = mf.load_manifest(Path(built["artifact"]))
    assert manifest["pitch_rubric"]["dimensions"]["thesis_clarity"] == 4.0
    assert manifest["pitch_rubric"]["status"] == "scored"
    mf.validate_manifest(manifest)


def test_missing_waterfall_sheet_fails_the_tie_check(tmp_path):
    spec = json.loads(VALUE_BRIDGE.read_text(encoding="utf-8"))
    spec["sheets"] = [sheet for sheet in spec["sheets"] if sheet["name"] != "Waterfall"]
    spec["charts"] = []
    spec_path = tmp_path / "value-bridge.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(Exception, match="checks-tie|waterfall|formula-error"):
        xlsx_build.build_workbook(spec_path=spec_path, out_path=tmp_path / "vb.xlsx")


def test_named_range_override_requires_a_declaration(tmp_path):
    spec = json.loads(VALUE_BRIDGE.read_text(encoding="utf-8"))
    spec["named_ranges"]["bridge_irr"] = "Bridge!$B$7"
    spec_path = tmp_path / "value-bridge.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(Exception, match="override"):
        xlsx_build.build_workbook(spec_path=spec_path, out_path=tmp_path / "vb.xlsx")


def test_missing_exhibit_id_is_a_usage_error(tmp_path):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    spec["slides"][3]["table_ids"] = ["t-missing"]
    spec_path = tmp_path / "pitch.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(Exception, match="unknown table"):
        pptx_build.load_spec(spec_path)


def test_rubric_file_matches_the_suite_and_has_pitch_dimensions():
    suite = json.loads((Path("benchmarks") / "073" / "suite.json").read_text(encoding="utf-8"))
    rubric = json.loads((Path("benchmarks") / "073" / "rubrics" / "rubric-v1.json").read_text(encoding="utf-8"))
    assert rubric["version"] == suite["rubric_version"]
    names = {dimension["name"] for dimension in rubric["dimensions"]}
    assert {"thesis_clarity", "evidence_quality", "catalyst_specificity",
            "valuation_rigor", "risk_handling", "structure_compliance"} <= names


def test_value_bridge_waterfall_handles_negative_contributions(tmp_path):
    spec = json.loads(VALUE_BRIDGE.read_text(encoding="utf-8"))
    for cell in spec["input_cells"]:
        if cell["cell_ref"] == "Inputs!$B$5":
            cell["value"] = -10.0
        if cell["cell_ref"] == "Inputs!$B$7":
            cell["value"] = 115.0
    spec_path = tmp_path / "value-bridge.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    result = xlsx_build.build_workbook(spec_path=spec_path, out_path=tmp_path / "vb.xlsx")
    workbook = openpyxl.load_workbook(result["artifact"], data_only=False)
    helper = workbook["Chart Data (waterfall)"]
    # Values: 100, 15, 10, -10 -> running 125 before the -10 step, so its bar
    # starts at 115 and draws a 10 bar downward.
    assert helper["B5"].value == 115.0
    assert helper["C5"].value == 10.0
    workbook.close()


def test_waterfall_helper_is_formula_bound():
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    # The value-bridge fixture is the one carrying the waterfall chart.
    bridge = json.loads(VALUE_BRIDGE.read_text(encoding="utf-8"))
    rows = next(sheet for sheet in bridge["sheets"] if sheet["name"] == "Waterfall")["rows"]
    assert all(str(row.get("formula", "")).startswith("=") for row in rows), rows


def test_build_sets_core_properties(tmp_path):
    built = pptx_build.build_deck(spec_path=PLANS / "pitch-10min.json", out_path=tmp_path / "pitch.pptx", model_path=MODEL)
    presentation = Presentation(built["artifact"])
    assert presentation.core_properties.title == "Sample Co - Investment Case"
    assert presentation.core_properties.author == "Agentii"


def test_template_description_covers_the_sequence():
    description = __import__("office.pptx_templates", fromlist=["pitch_template_description"]).pitch_template_description()
    for archetype in ("title_thesis", "company_snapshot", "industry_context", "business_overview",
                      "pillar", "catalyst", "valuation", "financials", "comparison",
                      "risk_rebuttal", "returns_ask"):
        assert archetype in description, archetype


def test_pymupdf_is_not_a_kernel_dependency():
    requirements = Path("requirements-dev.txt").read_text(encoding="utf-8").lower()
    deps = Path("scripts/office/deps.py").read_text(encoding="utf-8").lower()
    assert "pymupdf" not in requirements
    assert "pymupdf" not in deps


def test_reference_run_wires_pitch_checks(monkeypatch, tmp_path):
    """The reference runner must build a pitch deck's checks with pitch gates."""
    calls: list[dict] = []

    def fake_deck_checklist(deck, **kwargs):
        calls.append(kwargs)
        return []

    def fake_build_deck(**kwargs):
        out = Path(kwargs["out_path"])
        out.write_bytes(b"")
        return {"artifact": out, "gates": {}}

    monkeypatch.setattr(ck, "deck_checklist", fake_deck_checklist)
    monkeypatch.setattr(pptx_build, "build_deck", fake_build_deck)
    suite = Path(__file__).resolve().parents[1] / "benchmarks" / "073" / "suite.json"

    pitch = runner.run_reference(suite, "pitch-001", tmp_path / "pitch")
    deck = runner.run_reference(suite, "ic-001", tmp_path / "ic")

    assert pitch["ok"] and deck["ok"]
    assert calls[0]["pitch"] is True
    assert calls[1]["pitch"] is False
