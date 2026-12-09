"""Regression tests for the 2026-12-07 third analyze pass (Phase 19).

Findings: the shared feature pointer reverted to 054; the `scenarios` profile
declares an output profile without an orchestration marker; the spec status,
plan total, release-checklist check count and SC-024 coverage row drifted; and
the full reference sweep left generated artifacts untracked.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

from office import office_profiles

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
REPO = KIT.parent
SPEC = REPO / "specs" / "073-financial-xlsx-pptx"
PROFILES = KIT / "plugins" / "vertical-plugins" / "office-profiles"


@pytest.mark.skipif(
    not os.environ.get("AGENTII_REQUIRE_FEATURE_073"),
    reason="opt-in: the monorepo pointer is shared and session-owned",
)
def test_feature_pointer_targets_spec_073():
    pointer = json.loads((REPO / ".specify" / "feature.json").read_text(encoding="utf-8"))
    assert pointer["feature_directory"] == "specs/073-financial-xlsx-pptx"


def test_preflight_073_activates_the_pointer_before_checking():
    script = (KIT / "tests" / "acceptance" / "preflight_073.sh").read_text(encoding="utf-8")
    assert "specs/073-financial-xlsx-pptx" in script
    assert "feature_directory" in script
    # The activation must be a write to the pointer, not just an assertion.
    assert ">" in script and "POINTER" in script


def test_scenarios_profile_is_marked_orchestration_only():
    profile = yaml.safe_load((PROFILES / "scenarios.yaml").read_text(encoding="utf-8"))
    assert profile.get("orchestration_only") is True
    assert profile["tier"] == "meta"
    assert profile["office_need"] == "none"
    assert profile["office_enabled"] is False
    assert profile["profile_version"] == "1.1.0"
    # The schema accepts the marker.
    office_profiles.load_profile(PROFILES / "scenarios.yaml")


def test_orchestration_only_is_meta_only():
    profile = {
        "id": "bad", "tier": "V1", "office_need": "none", "office_enabled": False,
        "orchestration_only": True, "migration_checklist": [],
        "output_profile": {"formats": ["xlsx"], "templates": ["t"], "model_kinds": ["dcf"],
                           "deck_kinds": [], "companion_summary": "s", "degraded_fallback": "d"},
        "use_scenarios": ["x"],
    }
    findings = office_profiles._tier_findings(profile)
    assert any("orchestration" in finding and "meta" in finding for finding in findings), findings


def test_spec_status_records_gate_u_pass():
    status = next(
        line for line in (SPEC / "spec.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("**Status**")
    )
    assert "Gate U passed" in status


def test_plan_task_total_is_current_or_marked_historical():
    text = (SPEC / "plan.md").read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if "bringing the total to" in line)
    assert "301" in line or "at that time" in line.lower(), line
    assert "Gate V status (2026-12-07" in text


def test_release_checklist_check_counts_match_their_phases():
    text = (KIT / "tests" / "acceptance" / "release-checklist.md").read_text(encoding="utf-8")
    phase17 = next(line for line in text.splitlines() if line.startswith("| Phase 17 remediation"))
    phase18 = next(line for line in text.splitlines() if line.startswith("| Phase 18 remediation"))
    phase19 = next(line for line in text.splitlines() if line.startswith("| Phase 19 remediation"))
    assert "10,560" in phase17 and "11,049" not in phase17
    assert "11,049" in phase18
    assert "1518 passed" in phase19 and "11,050" in phase19


def test_coverage_sc024_lists_phase18_evidence():
    text = (SPEC / "coverage.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| SC-024 "))
    assert "T270" in row and "T277" in row, row


def test_reference_artifacts_have_an_ignore_policy():
    text = (KIT / ".gitignore").read_text(encoding="utf-8")
    for pattern in (
        "benchmarks/073/results/reference/*.pptx",
        "benchmarks/073/results/reference/*.xlsx",
        "benchmarks/073/results/reference/*-render/",
        "benchmarks/073/results/reference/*.pptx.*.json",
        "benchmarks/073/results/reference/**/*.pptx",
        "benchmarks/073/results/reference/**/*.xlsx",
    ):
        assert pattern in text, pattern
    readme = (KIT / "benchmarks" / "073" / "README.md").read_text(encoding="utf-8")
    assert "scorecard" in readme.lower() and "ignored" in readme.lower()
    # The policy must hold for the index, not only for future untracked files.
    tracked = subprocess.run(
        ["git", "ls-files", "benchmarks/073/results/reference"],
        cwd=KIT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    ignored = (
        ".pptx", ".xlsx", ".pptx.", ".xlsx.", "-render/", "-summary.md",
    )
    assert not [path for path in tracked if any(marker in path for marker in ignored)], tracked
