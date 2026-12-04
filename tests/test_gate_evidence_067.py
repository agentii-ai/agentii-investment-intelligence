"""Spec 067 US1 — positive/negative gate evidence."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validation_gate  # noqa: E402

POS = ROOT / "tests/fixtures/067/gate/positive/clean.md"
NEG = ROOT / "tests/fixtures/067/gate/negative/facts_count_mismatch.md"


def test_clean_artifact_passes_and_is_not_withheld():
    result = validation_gate.run_gate(POS)
    assert result["all_passed"] is True
    assert result["withheld"] is False
    assert all(r["verdict"] == "VERIFIED" for r in result["results"])


def test_broken_artifact_fails_with_field_both_values_and_gap_id():
    result = validation_gate.run_gate(NEG)
    assert result["withheld"] is True
    failed = [r for r in result["results"] if r["verdict"] == "REFUTED"]
    assert failed, result
    item = failed[0]
    assert item["failure_mode"] == "VALUE_MISMATCH"
    assert re.match(r"^[a-f0-9]{12}$", item["gap_id"])
    assert "facts_count" in item["reason"]
    assert "2" in item["reason"] and "1" in item["reason"]


def test_every_result_carries_a_check_basis():
    for path in (POS, NEG):
        result = validation_gate.run_gate(path)
        assert all(r["check_basis"] in {"gold_artifact", "reference_implementation", "rubric_only"}
                   for r in result["results"])


def test_default_gate_runs_the_us2_checks():
    result = validation_gate.run_gate(POS)
    ids = {r["check_id"] for r in result["results"]}
    assert {"figure.value", "figure.independence", "temporal.period",
            "source_evidence.complete", "source_set.audit"} <= ids


def test_clean_run_is_byte_identical():
    one = json.dumps(validation_gate.run_gate(POS), sort_keys=True)
    two = json.dumps(validation_gate.run_gate(POS), sort_keys=True)
    assert one == two


def test_missing_source_evidence_is_vacuous_not_a_pass():
    result = validation_gate.run_gate(NEG)
    evidence = [r for r in result["results"] if r["check_id"] == "source_evidence.complete"]
    assert evidence
    assert evidence[0]["verdict"] == "UNVERIFIED"
    assert evidence[0]["mechanism_outcome"] == "VACUOUS"


def test_empty_source_set_overrides_a_figure_self_reported_count():
    path = ROOT / "tests/fixtures/067/gate/negative/figure_source_set_bypass.md"
    result = validation_gate.run_gate(path)
    audit = [r for r in result["results"] if r["check_id"] == "source_set.audit"][0]
    assert audit["verdict"] == "UNVERIFIED"
    independence = [r for r in result["results"] if r["check_id"] == "figure.independence"][0]
    assert independence["verdict"] == "UNVERIFIED"
    assert independence["value_a"] == 0


def test_figure_with_stale_own_evidence_is_unverified():
    path = ROOT / "tests/fixtures/067/gate/negative/figure_stale_evidence.md"
    result = validation_gate.run_gate(path)
    evidence = [r for r in result["results"] if r["check_id"] == "source_evidence.complete"]
    assert len(evidence) >= 2, evidence
    assert any(r["verdict"] == "UNVERIFIED" and "rule_version" in r["evidence"][0]
               for r in evidence), evidence
    assert result["withheld"] is False


def test_malformed_internal_count_is_a_loud_defect(monkeypatch):
    monkeypatch.setattr(validation_gate, "check_gate_result", lambda result: ["missing n"])
    with pytest.raises(ValueError):
        validation_gate.run_gate(POS)


def test_unknown_problem_gets_an_explicit_unclassified_mode():
    assert validation_gate._failure_mode("SOMETHING_NEW: cannot classify") == "UNCLASSIFIED"


def test_claim_without_a_citation_is_refuted():
    path = ROOT / "tests/fixtures/067/gate/negative/missing_citation.md"
    result = validation_gate.run_gate(path)
    assert result["withheld"] is True
    failed = [r for r in result["results"] if r["verdict"] == "REFUTED"]
    assert any(r["failure_mode"] == "CITATION_MISSING" for r in failed), failed
    assert any("citation" in (r.get("field") or "").lower() for r in failed), failed
