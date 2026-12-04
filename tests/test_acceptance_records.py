"""Acceptance records separate measured Office open evidence from declared not_run gates."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1]
ACCEPTANCE = KIT / "tests" / "acceptance"
SPEC_ROOT = KIT.parent


def test_office_acceptance_records_measured_open_evidence():
    text = (ACCEPTANCE / "office-acceptance.md").read_text(encoding="utf-8")
    for token in (
        "2026-11-26",
        "11/11 models",
        "10 active workbook templates",
        "5/5 decks",
        "Checks",
    ):
        assert token in text
    assert "interactive" in text
    assert "not run" in text


def test_release_checklist_declares_the_not_run_exceptions():
    text = (ACCEPTANCE / "release-checklist.md").read_text(encoding="utf-8")
    for criterion in ("SC-012", "SC-018", "SC-024"):
        row = next(line for line in text.splitlines() if line.startswith(f"| {criterion}"))
        assert "not_run" in row, (criterion, row)
    assert "partially measured" in text


def test_analyst_protocol_states_the_pilot_is_not_run():
    text = (ACCEPTANCE / "analyst-pilot-protocol.md").read_text(encoding="utf-8")
    assert "SC-018" in text
    assert "not_run" in text


def test_release_checklist_acceptance_note_is_current():
    text = (ACCEPTANCE / "release-checklist.md").read_text(encoding="utf-8")
    assert "Microsoft Office 16.95.1 is installed" in text
    assert "Microsoft Office is not installed" not in text
    assert "PowerPoint-side SC-001/SC-011/SC-012 acceptance remains **not run**" not in text
    assert "PowerPoint 16.95.1 opens 5/5 pilot decks" in text


def test_release_checklist_runs_the_feature_pointer_preflight():
    text = (ACCEPTANCE / "release-checklist.md").read_text(encoding="utf-8")
    assert "AGENTII_REQUIRE_FEATURE_073=1" in text
    assert "test_active_feature_pointer_targets_spec_073" in text


def test_feature_pointer_preflight_script_is_073_specific():
    script = ACCEPTANCE / "preflight_073.sh"
    assert script.is_file()
    text = script.read_text(encoding="utf-8")
    assert "073-financial-xlsx-pptx" in text
    assert "AGENTII_REQUIRE_FEATURE_073=1" in text


def test_coverage_matrix_covers_every_requirement():
    spec_dir = SPEC_ROOT / "specs" / "073-financial-xlsx-pptx"
    coverage = spec_dir / "coverage.md"
    if not coverage.is_file():
        pytest.skip("coverage matrix is not present in a standalone kit checkout")
    spec = (spec_dir / "spec.md").read_text(encoding="utf-8")
    text = coverage.read_text(encoding="utf-8")
    frs = re.findall(r"\*\*FR-(\d+)\*\*", spec)
    scs = re.findall(r"\*\*SC-(\d+) —", spec)
    rows = [
        line for line in text.splitlines()
        if line.startswith("| FR-") or line.startswith("| SC-")
    ]
    assert len(rows) == len(frs) + len(scs)
    assert "UNMAPPED" not in text


@pytest.mark.skipif(
    not os.environ.get("AGENTII_REQUIRE_FEATURE_073"),
    reason="opt-in monorepo preflight: set AGENTII_REQUIRE_FEATURE_073=1",
)
def test_active_feature_pointer_targets_spec_073():
    pointer = SPEC_ROOT / ".specify" / "feature.json"
    if not pointer.is_file():
        pytest.skip("monorepo feature pointer is not present in a standalone kit checkout")
    payload = json.loads(pointer.read_text(encoding="utf-8"))
    assert payload["feature_directory"].rstrip("/").endswith("073-financial-xlsx-pptx")


def test_release_runbook_073_covers_preflight_and_declared_gaps():
    runbook = ACCEPTANCE / "release-runbook-073.md"
    assert runbook.is_file()
    text = runbook.read_text(encoding="utf-8")
    for token in (
        "preflight_073.sh",
        ".specify/feature.json",
        "AGENTII_WORKSPACE_ROOT",
        "SC-012",
        "SC-018",
        "SC-024",
    ):
        assert token in text


def test_every_deck_pilot_records_a_visual_render_gate():
    gates = json.loads((KIT / "tests/fixtures/office/pilots/gates.json").read_text(encoding="utf-8"))
    deck_pilots = {name: record for name, record in gates.items() if name.endswith("-deck")}
    assert deck_pilots
    for name, record in deck_pilots.items():
        assert record["gates"]["visual-render"] == "pass", name
