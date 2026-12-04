"""Spec 067 US2 — four-axis source evidence and hash mismatch."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validation_gate  # noqa: E402

ART = ROOT / "tests/fixtures/067/gate/positive/clean.md"
POS = json.loads((ROOT / "tests/fixtures/067/source/positive/complete.json").read_text())
NEG = json.loads((ROOT / "tests/fixtures/067/source/negative/missing_version.json").read_text())


def _result(evidence, current_hash=None):
    return validation_gate._source_evidence_result(evidence, current_hash=current_hash)


def test_complete_evidence_passes():
    result = _result(POS, current_hash=POS["content_hash"])
    assert result["verdict"] == "VERIFIED"


def test_missing_version_or_snapshot_is_unverified():
    result = _result(NEG)
    assert result["verdict"] == "UNVERIFIED"
    assert result["failure_mode"] == "SOURCE_VERSION_MISMATCH"
    assert "rule_version" in result["evidence"][0] and "snapshot_ref" in result["evidence"][0]


def test_hash_mismatch_is_refuted_and_withholds():
    result = _result(POS, current_hash="b" * 64)
    assert result["verdict"] == "REFUTED"
    assert result["failure_mode"] == "SOURCE_VERSION_MISMATCH"
    gate = validation_gate.run_gate(
        ART, source_evidence=POS, current_hash="b" * 64
    )
    assert gate["withheld"] is True


def test_four_dates_are_distinct_axes():
    assert POS["publication_date"] != POS["retrieval_date"]
    assert POS["data_as_of"] != POS["publication_date"]


def test_missing_data_as_of_is_unverified():
    evidence = dict(POS)
    evidence.pop("data_as_of")
    result = _result(evidence)
    assert result["verdict"] == "UNVERIFIED"
    assert "data_as_of" in result["evidence"][0]
