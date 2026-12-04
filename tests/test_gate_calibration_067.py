"""Spec 067 SC-022 — every check has a red and a green fixture."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validation_gate  # noqa: E402

FIGURE_NEG = ROOT / "tests/fixtures/067/gate/negative/figure_mismatch.md"
SINGLE_NEG = ROOT / "tests/fixtures/067/gate/negative/figure_single_source.md"
TEMPORAL_NEG = ROOT / "tests/fixtures/067/gate/negative/temporal_5_02.md"


def test_every_registered_check_has_positive_and_negative_fixtures():
    assert validation_gate.CHECK_REGISTRY
    for check_id, pair in validation_gate.CHECK_REGISTRY.items():
        for direction in ("positive", "negative"):
            path = ROOT / pair[direction]
            assert path.is_file(), f"{check_id} missing {direction} fixture: {path}"
            assert path.stat().st_size > 0, f"{check_id} {direction} fixture is empty"


def test_registry_covers_every_gate_check_family():
    assert {
        "g1.artifact",
        "check45.counts",
        "figure.value",
        "figure.independence",
        "temporal.period",
        "source_evidence.complete",
        "source_set.audit",
    } <= set(validation_gate.CHECK_REGISTRY)


def test_checks_vary_in_both_directions():
    clean = validation_gate.run_gate(ROOT / "tests/fixtures/067/gate/positive/clean.md")
    assert all(r["verdict"] == "VERIFIED" for r in clean["results"]), clean

    for artifact, check_id, expected in (
        (FIGURE_NEG, "figure.value", "REFUTED"),
        (SINGLE_NEG, "figure.independence", "UNVERIFIED"),
        (TEMPORAL_NEG, "temporal.period", "REFUTED"),
    ):
        result = validation_gate.run_gate(artifact)
        rows = [r for r in result["results"] if r["check_id"] == check_id]
        assert rows, (check_id, result)
        assert rows[0]["verdict"] == expected, rows[0]
