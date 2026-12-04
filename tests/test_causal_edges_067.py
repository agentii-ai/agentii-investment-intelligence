"""Spec 067 US4 — the closed causal-edge vocabulary."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validation_gate import EDGE_TYPES, validate_edges  # noqa: E402


def test_known_edge_types_pass():
    assert EDGE_TYPES == {"CAUSED", "INFLUENCED", "PRECEDENT_FOR"}
    assert validate_edges([
        {"edge_type": "CAUSED"}, {"edge_type": "INFLUENCED"},
        {"edge_type": "PRECEDENT_FOR"},
    ]) == []


def test_unknown_edge_type_is_rejected():
    problems = validate_edges([{"edge_type": "RELATED_TO"}])
    assert problems and "unlisted edge_type" in problems[0]
