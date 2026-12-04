"""Spec 067 — the gate JSON result matches the contract shape."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validation_gate  # noqa: E402

SCHEMA = ROOT.parent / "specs/067-agent-validation-layer/contracts/gate-result.schema.json"
POS = ROOT / "tests/fixtures/067/gate/positive/clean.md"
NEG = ROOT / "tests/fixtures/067/gate/negative/facts_count_mismatch.md"


@pytest.mark.parametrize("artifact", [POS, NEG])
def test_every_result_validates_against_the_json_schema(artifact):
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    result = validation_gate.run_gate(artifact)
    for item in result["results"]:
        jsonschema.validate(item, schema)


def test_summary_has_withheld_and_verifier_version():
    result = validation_gate.run_gate(POS)
    assert set(result) >= {"artifact", "verifier_version", "results", "all_passed", "withheld"}
    assert result["verifier_version"] == result["results"][0]["verifier_version"]


def test_verifier_version_is_frozen():
    import pytest
    from verifier_version import compute_verifier_version

    with pytest.raises(RuntimeError):
        validation_gate.run_gate(POS, expected_verifier_version="not-the-current-version")
    assert compute_verifier_version()


def test_verifier_hash_covers_every_gate_module():
    from verifier_version import VERIFIER_MODULES

    assert {
        "g1_gate.py",
        "validation_gate.py",
        "validation_ids.py",
        "source_set_audit.py",
        "figure_checks.py",
        "temporal_checks.py",
        "promotion.py",
        "promotion_archive.py",
        "promotion_pipeline.py",
        "journal.py",
        "count_report.py",
        "prov_o.py",
    } <= set(VERIFIER_MODULES)


def test_gate_record_is_byte_identical_on_a_clean_rerun():
    one = json.dumps(validation_gate.run_gate(POS), sort_keys=True)
    two = json.dumps(validation_gate.run_gate(POS), sort_keys=True)
    assert one == two


def test_gap_id_is_stable_for_the_same_failure():
    one = validation_gate.run_gate(NEG)
    two = validation_gate.run_gate(NEG)
    a = [r["gap_id"] for r in one["results"] if r.get("gap_id")]
    b = [r["gap_id"] for r in two["results"] if r.get("gap_id")]
    assert a == b and a
