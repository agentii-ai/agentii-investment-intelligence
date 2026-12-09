"""Pitch-deck grammar: archetypes, budget, argument gates and rubric (T242–T247)."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from office import office_gates as og, pitch_argument

pytestmark = pytest.mark.office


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
        "sections": [{"id": "case", "conclusion": "The case is strong and fully evidenced."}],
        "slide_budget": {"minutes": 10, "min_slides": 8, "max_slides": 12},
        "slides": slides,
        "tables": [
            {"id": "t-generic", "columns": ["Metric", "Value"], "rows": [["Revenue", 1.0]]},
            {"id": "t-catalyst", "columns": ["Event", "Horizon"], "rows": [["NRC approval", "medium"]]},
            {"id": "t-risk", "columns": ["Risk", "Rebuttal"],
             "rows": [["Input costs", "Pass-through clauses"], ["Concentration", "Contract extensions"]]},
            {"id": "t-ask", "columns": ["Target", "Upside"], "rows": [["100", "25%"]]},
        ],
    }


def test_clean_spec_passes_the_skeleton_and_argument():
    spec = _spec()
    skeleton = pitch_argument.pitch_skeleton_report(spec)
    assert skeleton.issues == []
    assert pitch_argument.pitch_argument_issues(spec) == []


def test_content_slide_without_archetype_fails():
    spec = _spec()
    spec["slides"][1].pop("archetype")
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert any("no archetype" in issue for issue in issues)


def test_bookend_with_archetype_fails():
    spec = _spec()
    spec["slides"][0]["archetype"] = "other"
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert any("must not carry an archetype" in issue for issue in issues)


def test_out_of_order_archetype_fails():
    spec = _spec()
    spec["slides"][11]["archetype"] = "title_thesis"
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert any("out of the normative order" in issue for issue in issues)


def test_missing_required_page_fails():
    spec = _spec()
    spec["slides"] = [slide for slide in spec["slides"] if slide.get("archetype") != "catalyst"]
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert any("required catalyst page is missing" in issue for issue in issues)


def test_pillar_count_outside_range_fails():
    spec = _spec()
    spec["slides"] = [slide for slide in spec["slides"] if slide.get("archetype") != "pillar"]
    spec["slides"].insert(5, _content(6, "pillar", evidence_refs=["Source: model"]))
    spec["slides"].insert(6, _content(7, "pillar", evidence_refs=["Source: model"]))
    # reindex to keep slide_index contiguous for the report's sort
    for index, slide in enumerate(spec["slides"], start=1):
        slide["slide_index"] = index
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert any("2 pillar pages" in issue for issue in issues)


def test_over_budget_deck_fails():
    spec = _spec()
    spec["slide_budget"]["max_slides"] = 9
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert any("outside the declared" in issue for issue in issues)


def test_pillar_without_evidence_fails():
    spec = _spec()
    next(slide for slide in spec["slides"] if slide.get("archetype") == "pillar").pop("evidence_refs")
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("no evidence reference" in issue for issue in issues)


def test_catalyst_without_observable_event_fails():
    spec = _spec()
    catalyst = next(slide for slide in spec["slides"] if slide.get("archetype") == "catalyst")
    catalyst["content_blocks"] = [{"type": "timeline"}]
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("no observable event" in issue for issue in issues)
    assert any("no horizon" in issue for issue in issues)


def test_risk_slide_must_be_two_column():
    spec = _spec()
    table = next(item for item in spec["tables"] if item["id"] == "t-risk")
    table["columns"] = ["Risk", "Likelihood", "Rebuttal"]
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("exactly two columns" in issue for issue in issues)


def test_risk_rows_outside_range_fails():
    spec = _spec()
    table = next(item for item in spec["tables"] if item["id"] == "t-risk")
    table["rows"].append(["Third risk", "Third rebuttal"])
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("3 risks" in issue for issue in issues)


def test_ask_missing_field_fails():
    spec = _spec()
    ask = next(slide for slide in spec["slides"] if slide.get("archetype") == "returns_ask")
    ask["ask"].pop("upside_pct")
    issues = pitch_argument.pitch_argument_issues(spec)
    assert any("missing upside_pct" in issue for issue in issues)


def test_rubric_not_supplied_is_not_run():
    report = pitch_argument.pitch_rubric_report(_spec())
    assert report["status"] == "not_run"
    assert report["warnings"]


def test_rubric_below_floor_warns():
    spec = _spec()
    spec["pitch_rubric"] = {
        "thesis_clarity": 4.0,
        "evidence_quality": 4.0,
        "catalyst_specificity": 2.0,
        "valuation_rigor": 4.0,
        "risk_handling": 4.0,
        "floor": 3.0,
    }
    report = pitch_argument.pitch_rubric_report(spec)
    assert report["status"] == "scored"
    assert any("catalyst_specificity" in warning for warning in report["warnings"])


def test_check_deck_records_the_pitch_rubric(tmp_path):
    from office import pptx_build, pptx_check

    root = Path(__file__).resolve().parent / "fixtures" / "office"
    result = pptx_build.build_deck(
        spec_path=root / "slide-plans" / "pitch-10min.json",
        out_path=tmp_path / "pitch10.pptx",
        model_path=root / "workbooks" / "deck-model.xlsx",
    )
    checked = pptx_check.check_deck(result["artifact"], pitch=True)
    assert checked["gates"]["pitch-skeleton"] == "pass"
    assert checked["gates"]["pitch-argument"] == "pass"
    assert checked["pitch_rubric"]["status"] == "scored"


def test_house_pitch_template_exposes_the_sequence():
    from office import pptx_templates

    description = pptx_templates.pitch_template_description()
    assert "title_thesis" in description
    assert "returns_ask" in description
    assert "8-12 slides per ten minutes" in description


def test_gate_wrappers_are_blocking_and_advisory():
    spec = _spec()
    assert og.gate_pitch_skeleton(spec).status == "pass"
    assert og.gate_pitch_argument(spec).status == "pass"
    assert og.gate_pitch_rubric(spec).status == "warn"  # not supplied is advisory
    broken = copy.deepcopy(spec)
    broken["slides"][1].pop("archetype")
    assert og.gate_pitch_skeleton(broken).status == "fail"
    assert "pitch-skeleton" in og.BLOCKING
    assert "pitch-argument" in og.BLOCKING
    assert "pitch-rubric" not in og.BLOCKING
