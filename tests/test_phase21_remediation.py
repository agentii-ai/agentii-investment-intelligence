"""Regression tests for the fifth analyze pass (Phase 21, 2026-12-09).

The findings: a free-form manifest profile id could select the workbook gate set
for a deck; citation bindings were skipped or falsely required a model; the
trace report assumed every citation resolved; evidence refs used a heuristic
instead of a declared citation; and two small pitch/review edges remained.
"""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest
from pptx import Presentation

from office import manifest as mf, pitch_argument, pptx_build, review
from office.paths import GateError

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
FIXTURES = KIT / "tests" / "fixtures" / "office"
PLANS = FIXTURES / "slide-plans"
MODEL = FIXTURES / "workbooks" / "deck-model.xlsx"


def _artifact(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("ppt/presentation.xml", "<p:presentation/>")
    return path


def _manifest(gate_profile: str, artifact_type: str = "xlsx") -> dict:
    artifact = _artifact(Path("/tmp") / f"phase21-{artifact_type}.{artifact_type}")
    gates = [
        mf.make_gate(gate, "pass")
        for gate in (
            "edit-checkpoint", "preservation", "formula-error",
            "structure", "office-compat", "manifest",
        )
    ]
    return mf.new_manifest(
        artifact_path=artifact,
        artifact_type=artifact_type,
        spec_version="2.0",
        spec_hash="sha256:" + "0" * 64,
        template={"id": "t", "version": "1.0.0"},
        tokens={"version": "1.2.0", "hash": "sha256:" + "1" * 64},
        profile={"id": "demo", "version": "1.0.0"},
        source_hashes=["sha256:" + "2" * 64],
        as_of_date="2026-12-09",
        gates=gates,
        gate_profile=gate_profile,
    )


def test_gate_profile_is_bound_to_the_artifact_type():
    manifest = _manifest("workbook-edit", "pptx")
    issues = mf.manifest_payload_issues(manifest)
    assert any("gate_profile" in issue and "xlsx" in issue for issue in issues), issues
    with pytest.raises(GateError, match="gate_profile"):
        mf.write_manifest(Path("/tmp/phase21.pptx"), manifest)


def test_legacy_manifest_without_gate_profile_uses_build_gates():
    manifest = _manifest("build")
    manifest.pop("gate_profile")
    required = mf.required_gates_for(manifest)
    assert "office-compat" in required and "numeric-provenance" in required


def test_citation_only_bindings_do_not_require_a_model():
    spec = {
        "bindings": [{
            "id": "b1", "slide_index": 1, "object_id": "o1",
            "target": {"kind": "citation", "citation_url": "https://example.com/src"},
        }]
    }
    assert review.binding_issues(spec, None) == []


def test_empty_citation_url_is_rejected():
    spec = {
        "bindings": [{
            "id": "b1", "slide_index": 1, "object_id": "o1",
            "target": {"kind": "citation", "citation_url": ""},
        }]
    }
    issues = review.binding_issues(spec, MODEL)
    assert any("citation" in issue.lower() for issue in issues), issues


def test_unknown_binding_kind_is_rejected():
    spec = {
        "bindings": [{
            "id": "b1", "slide_index": 1, "object_id": "o1",
            "target": {"kind": "mystery"},
        }]
    }
    issues = review.binding_issues(spec, MODEL)
    assert any("unknown" in issue.lower() for issue in issues), issues


def test_trace_report_rejects_a_fabricated_citation(tmp_path):
    deck = pptx_build.build_deck(
        spec_path=PLANS / "industry-peer.json",
        out_path=tmp_path / "sector.pptx",
        model_path=MODEL,
    )
    presentation = Presentation(deck["artifact"])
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
    presentation.save(deck["artifact"])
    report = review.trace_report(deck["artifact"], MODEL)
    assert any("citation" in issue.lower() for issue in report["issues"]), report


def _pitch_spec(*, evidence=("SMPL 10-K FY2025; Agentii model",), source_footers=None):
    slides = [
        {"slide_index": 1, "kind": "content", "archetype": "title_thesis",
         "title": "Buy SMPL", "message": "m"},
        {"slide_index": 2, "kind": "content", "archetype": "company_snapshot",
         "title": "Snapshot", "message": "m"},
    ]
    for index in range(3, 6):
        slides.append({
            "slide_index": index, "kind": "content", "archetype": "pillar",
            "title": "Pillar", "message": "m", "evidence_refs": list(evidence),
            "source_footer": "SMPL 10-K FY2025; Agentii model",
        })
    slides.extend([
        {"slide_index": 6, "kind": "content", "archetype": "catalyst",
         "title": "Catalyst", "message": "m",
         "content_blocks": [{"type": "timeline", "observable_event": "launch", "horizon": "near"}]},
        {"slide_index": 7, "kind": "content", "archetype": "valuation",
         "title": "Valuation", "message": "m"},
        {"slide_index": 8, "kind": "content", "archetype": "risk_rebuttal",
         "title": "Risks", "message": "m", "table_ids": ["risk-table"]},
        {"slide_index": 9, "kind": "content", "archetype": "returns_ask",
         "title": "Ask", "message": "m",
         "ask": {"target_price": 100, "upside_pct": 20, "horizon": "12m", "action": "buy"}},
    ])
    spec = {
        "deck_type": "pitch-deck",
        "spec_version": "2.2",
        "slides": slides,
        "tables": [{"id": "risk-table", "columns": ["Risk", "Rebuttal"], "rows": [["a", "b"]]}],
    }
    if source_footers is not None:
        spec["source_footers"] = source_footers
    return spec


def test_evidence_must_match_a_declared_citation_exactly():
    # Prefix/containment is not evidence: the specific string is not declared.
    spec = _pitch_spec(evidence=("SMPL 10-K FY2025, backlog note",))
    issues = pitch_argument.pillar_evidence_issues(spec)
    assert any("does not resolve" in issue for issue in issues), issues
    spec["source_footers"] = [{
        "slide_index": index,
        "citation": "SMPL 10-K FY2025, backlog note",
    } for index in (3, 4, 5)]
    assert pitch_argument.pillar_evidence_issues(spec) == []


def test_optional_only_rubric_is_incomplete():
    spec = _pitch_spec()
    spec["pitch_rubric"] = {"falsification": 4}
    report = pitch_argument.pitch_rubric_report(spec)
    assert report["status"] == "incomplete", report
