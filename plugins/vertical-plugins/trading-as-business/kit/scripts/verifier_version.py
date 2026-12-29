#!/usr/bin/env python3
"""Spec 067 — frozen verifier version.

The hash covers the gate implementation and the normative contracts. A skill
cannot edit the verifier at runtime; `assert_frozen` checks that the computed
hash still matches the value recorded on the run.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# scripts/ → agentii-investment-intelligence/ → agenzym/
_CONTRACTS = _HERE.parents[1] / "specs" / "067-agent-validation-layer" / "contracts"

# Every module whose behaviour can change a verdict is part of the verifier.
VERIFIER_MODULES = (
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
)


def _digest(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for path in sorted(paths):
        if path.is_file():
            h.update(path.name.encode("utf-8"))
            h.update(path.read_bytes())
    return h.hexdigest()[:16]


def compute_verifier_version() -> str:
    files = [_HERE / name for name in VERIFIER_MODULES]
    files += sorted(_CONTRACTS.glob("*.json"))
    files += sorted(_CONTRACTS.glob("*.md"))
    return _digest(files)


def assert_frozen(expected: str | None) -> str:
    actual = compute_verifier_version()
    if expected and expected != actual:
        raise RuntimeError(
            f"verifier version mismatch: run expected {expected}, current {actual}"
        )
    return actual


__all__ = ["VERIFIER_MODULES", "compute_verifier_version", "assert_frozen"]
