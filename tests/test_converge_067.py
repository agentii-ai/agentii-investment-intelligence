"""Spec 067 US3 — convergence record semantics."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validation_gate import convergence_from_converge, convergence_record  # noqa: E402


def test_settled_record():
    record = convergence_record(round_count=3, settled=True, last_change=None,
                                ceiling_hit=False, settling_evidence=["id-set stable"])
    assert record["settled"] is True
    assert record["ceiling_hit"] is False


def test_ceiling_is_reported_not_truncated():
    record = convergence_record(round_count=10, settled=False, last_change="answer v9",
                                ceiling_hit=True)
    assert record["ceiling_hit"] is True
    assert record["settled"] is False
    assert record["last_change"] == "answer v9"


def test_settled_and_ceiling_are_mutually_exclusive():
    with pytest.raises(ValueError):
        convergence_record(round_count=2, settled=True, last_change=None, ceiling_hit=True)


def test_converge_status_maps_to_a_record():
    record = convergence_from_converge({"status": "converged", "findings": 0})
    assert record["settled"] is True
    gaps = convergence_from_converge({"status": "gaps_found", "findings": 2})
    assert gaps["settled"] is False
    assert gaps["ceiling_hit"] is False
