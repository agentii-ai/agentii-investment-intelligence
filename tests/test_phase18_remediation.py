"""Regression tests for the 2026-12-07 second analyze pass (Phase 18).

The findings: the benchmark's advisory `warn` status breaks scorecards and the
published reference evidence; the pitch command still advertises a Markdown
output; non-pitch deck profiles do not declare their skeleton/budget; FR-078 and
SC-041 are ambiguous about valuation/financials and the v2.0 legacy path; the
research/clarification counts drifted; the feature pointer is not 073; and two
small fixture/doc drifts.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import jsonschema
import pytest

from office.benchmark import checks as ck, runner, scoring

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
SPEC_ROOT = KIT.parent / "specs" / "073-financial-xlsx-pptx"
CONTRACTS = KIT / "contracts"
PLANS = KIT / "tests" / "fixtures" / "office" / "slide-plans"


def _scorecard_with(status: str) -> dict:
    return {
        "task_id": "pitch-test",
        "run_type": "reference_only",
        "deterministic_checks": [{"id": "pitch-rubric", "status": status, "evidence": "advisory"}],
        "reviewer_scores": [],
        "total": 100.0,
        "cost": 0.0,
        "time": 0.0,
        "status": "pass",
        "caveats": [],
        "cache_hit_rate": 0.0,
        "turns": 0,
    }


def test_benchmark_schema_accepts_an_advisory_warn_check():
    schema = json.loads((CONTRACTS / "benchmark.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(_scorecard_with("warn"))


def test_score_task_treats_an_advisory_warn_as_non_failing(tmp_path, monkeypatch):
    def fake_deck_checks(path, native_chart, render_dir, pitch=False):
        return [ck.CheckResult("pitch-rubric", "warn", "below floor: catalyst_specificity")]

    monkeypatch.setattr(scoring, "_deck_checks", fake_deck_checks)
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(b"PK\x03\x04")
    result = scoring.score_task(
        {"id": "pitch-test", "kind": "pitch_deck", "deliverables": ["pptx"], "native_chart": False},
        [deck],
        out_dir=tmp_path,
    )
    assert result["ok"] is True
    card = json.loads(Path(result["scorecard"]).read_text(encoding="utf-8"))
    assert card["status"] == "pass"
    assert card["total"] == 100.0
    assert any("advisory" in caveat for caveat in card["caveats"]), card["caveats"]


def test_reference_pitch_012_passes_with_the_current_kernel(tmp_path):
    result = runner.run_reference("benchmarks/073/suite.json", "pitch-012", tmp_path)
    assert result["ok"] is True, result
    statuses = {check["id"]: check["status"] for check in result["checks"]}
    assert statuses["pitch-skeleton"] == "pass"
    assert statuses["pitch-argument"] == "pass"
    assert statuses["pitch-rubric"] in {"pass", "warn"}


# ---------------------------------------------------------------------------
# Authoring path and profile coverage


def test_pitch_command_names_the_native_pptx_output():
    """FR-078 — the pitch deliverable is the native .pptx primary and the .md a
    degraded fallback. Since FR-E08(b) (2026-12-29) the 85 `/agentii:<name>` wrappers
    are generated flat skill pointers (the hand-written plugin commands are gone), so
    the wording lives in the skill's `## Output File` — the wrapper names the skill."""
    text = (KIT / "plugins" / "vertical-plugins" / "models-and-pitches" / "skills"
            / "pitch-deck" / "SKILL.md").read_text(encoding="utf-8")
    assert "Primary deliverable" in text
    pptx_index = text.find("_pitch-deck_{affix}.pptx")
    md_index = text.find("_pitch-deck_{affix}.md")
    assert 0 <= pptx_index < md_index
    assert "Degraded fallback" in text


def test_every_declared_deck_kind_has_a_skeleton_and_budget():
    import yaml

    profiles = KIT / "plugins" / "vertical-plugins" / "office-profiles"
    for path in sorted(profiles.glob("*.yaml")):
        if path.name == "index.yaml":
            continue
        profile = yaml.safe_load(path.read_text(encoding="utf-8"))
        output = profile.get("output_profile") or {}
        deck_types = output.get("deck_types") or {}
        for kind in output.get("deck_kinds") or []:
            assert kind in deck_types, (path.name, kind, sorted(deck_types))
            assert deck_types[kind].get("skeleton"), (path.name, kind)
            assert deck_types[kind].get("budget"), (path.name, kind)


# ---------------------------------------------------------------------------
# Spec wording and record reconciliation


def _spec() -> str:
    return (SPEC_ROOT / "spec.md").read_text(encoding="utf-8")


def test_fr078_scopes_valuation_and_financials_together():
    text = _spec()
    row = next(line for line in text.splitlines() if line.startswith("- **FR-078**"))
    assert "valuation" in row and "financials" in row
    assert "every other archetype is required" not in row
    assert "one of the two" in row or "valuation/financials" in row


def test_sc041_scopes_the_legacy_v20_path():
    text = _spec()
    row = next(line for line in text.splitlines() if line.startswith("- **SC-041"))
    assert "legacy" in row.lower() or "newly authored" in row.lower()
    assert "not_run" in row or "grammar-conformant" in row


def test_research_counts_are_current():
    tasks = (SPEC_ROOT / "tasks.md").read_text(encoding="utf-8")
    plan = (SPEC_ROOT / "plan.md").read_text(encoding="utf-8")
    research = (SPEC_ROOT / "research.md").read_text(encoding="utf-8")
    assert "R38" in research and "R42" in research
    assert "R1–R37" not in tasks
    assert "R1–R37" not in plan
    assert "37 research decisions" not in plan
    assert "42 research decisions" in plan or "R1–R42" in plan
    assert "deck-spec v2.1 bump" not in plan


def test_data_model_states_the_pitch_title_limit():
    text = (SPEC_ROOT / "data-model.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if "one-sentence action title ≤20 words" in line)
    assert "pitch-deck" in row and "12 words" in row, row


def test_lightning_fixture_has_a_consensus_contrast():
    spec = json.loads((PLANS / "pitch-lightning.json").read_text(encoding="utf-8"))
    thesis = next(slide for slide in spec["slides"] if slide.get("archetype") == "title_thesis")
    assert str(thesis.get("consensus_contrast") or "").strip()


@pytest.mark.skipif(
    not os.environ.get("AGENTII_REQUIRE_FEATURE_073"),
    reason="opt-in: the monorepo pointer is shared and session-owned",
)
def test_feature_pointer_targets_spec_073():
    pointer = json.loads((SPEC_ROOT.parent.parent / ".specify" / "feature.json").read_text(encoding="utf-8"))
    assert pointer["feature_directory"] == "specs/073-financial-xlsx-pptx"
