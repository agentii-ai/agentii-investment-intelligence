"""Regression tests for the sixth analyze pass (Phase 22, 2026-12-09).

Findings: refresh/sync ignored the deck-argument and pitch blocking gates;
check-pptx only counted trace bullets; trace citations still accepted prefixes;
citation URLs were only checked for non-emptiness; and a manifest write failure
could leave an unmanifested deliverable at the output path.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from pptx import Presentation

from office import manifest as mf, pptx_build, pptx_check, pptx_refresh, review
from office.paths import GateError

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
FIXTURES = KIT / "tests" / "fixtures" / "office"
PLANS = FIXTURES / "slide-plans"
DECKS = FIXTURES / "decks"
MODEL = FIXTURES / "workbooks" / "deck-model.xlsx"


def _render() -> dict:
    return {"ok": True, "status": "rendered", "pngs": []}


def _built_deck(tmp_path: Path) -> Path:
    return Path(pptx_build.build_deck(
        spec_path=PLANS / "industry-peer.json",
        out_path=tmp_path / "sector.pptx",
        model_path=MODEL,
    )["artifact"])


def test_refresh_blocks_a_failed_deck_argument():
    with pytest.raises(GateError, match="deck-argument"):
        pptx_refresh._enforce_qc({"gates": {"deck-argument": "fail"}, "issues": [], "numbers": []})


def test_refresh_blocks_a_failed_pitch_argument():
    with pytest.raises(GateError, match="pitch-argument"):
        pptx_refresh._enforce_qc({"gates": {"pitch-argument": "fail"}, "issues": [], "numbers": []})


def test_check_deck_rejects_a_fabricated_citation(tmp_path):
    deck = _built_deck(tmp_path)
    presentation = Presentation(deck)
    changed = False
    for slide in presentation.slides:
        if not slide.has_notes_slide:
            continue
        notes = slide.notes_slide.notes_text_frame
        if "Peer A 10-K FY2025" in notes.text:
            notes.text = notes.text.replace("Peer A 10-K FY2025", "made-up citation", 1)
            changed = True
            break
    assert changed
    presentation.save(deck)
    result = pptx_check.check_deck(deck, render_result=_render())
    assert result["gates"].get("traceability") == "fail", result["gates"]
    assert any("citation" in issue.lower() for issue in result["issues"]), result["issues"]


def test_trace_citation_resolution_is_exact():
    citations = {"peer filings fy2025; agentii analysis"}
    assert review._citation_resolves("Peer filings FY2025; Agentii analysis", citations, set())
    assert not review._citation_resolves("Peer", citations, set())
    assert not review._citation_resolves("made-up", citations, set())


def test_citation_url_must_look_like_a_citation():
    spec = {
        "bindings": [{
            "id": "b1", "slide_index": 1, "object_id": "o1",
            "target": {"kind": "citation", "citation_url": "not-a-url"},
        }]
    }
    issues = review.binding_issues(spec, None)
    assert any("citation" in issue.lower() for issue in issues), issues


def test_citation_binding_must_name_a_real_slide(tmp_path):
    deck = _built_deck(tmp_path)
    spec = {
        "bindings": [{
            "id": "b1", "slide_index": 99, "object_id": "o1",
            "target": {"kind": "citation", "citation_url": "https://example.com/src"},
        }]
    }
    issues = review.binding_issues(spec, None, deck_path=deck)
    assert any("slide 99" in issue for issue in issues), issues


def test_refresh_write_failure_leaves_no_deliverable(tmp_path, monkeypatch):
    deck = Path(pptx_build.build_deck(
        spec_path=PLANS / "pitch-12.json",
        out_path=tmp_path / "deck.pptx",
        model_path=MODEL,
    )["artifact"])
    mapping = tmp_path / "mapping.json"
    mapping.write_text(json.dumps({"changes": [{"find": 540, "replace": 560}],
                                   "standard": {"suffix": "", "decimals": 1}}), encoding="utf-8")
    out = tmp_path / "refreshed.pptx"

    def fail(*args, **kwargs):
        raise GateError("forced manifest failure")

    monkeypatch.setattr(pptx_refresh.pptx_check, "check_deck", lambda *args, **kwargs: {
        "ok": True,
        "gates": {
            "number-consistency": "pass", "traceability": "pass",
            "design-conformance": "pass", "visual-render": "pass",
        },
        "issues": [], "numbers": [], "design": [],
    })
    monkeypatch.setattr(pptx_refresh.mf, "write_manifest", fail)
    with pytest.raises(GateError, match="forced manifest"):
        pptx_refresh.refresh_deck(path=deck, mapping_path=mapping, out_path=out, approve=True)
    assert not out.exists()
