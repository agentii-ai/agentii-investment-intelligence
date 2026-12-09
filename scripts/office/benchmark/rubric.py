"""Blind rubric scoring scaffold (FR-147).

A reviewer scores each dimension on the task's own rubric levels. The harness never
grades its own output; reviewer identities are blinded in the scorecard.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from ..paths import UsageError

DEFAULT_DIMENSIONS = (
    "substance",
    "model_ties",
    "language",
    "layout",
    "template_compliance",
    "thesis_clarity",
    "evidence_quality",
    "catalyst_specificity",
    "valuation_rigor",
    "risk_handling",
    "structure_compliance",
    "deterministic_checks",
)

MAX_PER_DIMENSION = 5.0


def validate_rubric(rubric: Mapping) -> None:
    if not rubric.get("version"):
        raise UsageError("rubric has no version")
    dimensions = rubric.get("dimensions") or []
    if not dimensions:
        raise UsageError("rubric has no dimensions")
    names = [dimension.get("name") for dimension in dimensions]
    if len(set(names)) != len(names):
        raise UsageError("rubric dimension names are not unique")
    for dimension in dimensions:
        levels = dimension.get("levels") or []
        if len(levels) < 2:
            raise UsageError(f"rubric dimension {dimension.get('name')} has fewer than two levels")


def score_dimensions(
    rubric: Mapping,
    scores: Sequence[Mapping],
) -> list[dict]:
    """Validate reviewer scores against the rubric's own dimensions."""
    validate_rubric(rubric)
    known = {dimension["name"] for dimension in rubric["dimensions"]}
    rows = []
    for entry in scores:
        name = entry.get("dimension")
        if name not in known:
            raise UsageError(f"unknown rubric dimension: {name}")
        score = float(entry.get("score", 0))
        maximum = float(entry.get("max", MAX_PER_DIMENSION))
        if score < 0 or score > maximum:
            raise UsageError(f"score for {name} is outside 0..{maximum}")
        rows.append({"dimension": name, "score": score, "max": maximum, "note": entry.get("note", "")})
    return rows


def total(rows: Sequence[Mapping]) -> dict:
    points = sum(float(row["score"]) for row in rows)
    maximum = sum(float(row["max"]) for row in rows) or 1.0
    return {"points": round(points, 2), "max": round(maximum, 2), "percent": round(points / maximum, 4)}


def blind(scorecard: Mapping) -> dict:
    """Remove reviewer identity before aggregation."""
    scrubbed = dict(scorecard)
    scrubbed.pop("reviewer", None)
    scrubbed.pop("reviewer_id", None)
    scrubbed["reviewer_scores"] = [
        {key: value for key, value in row.items() if key not in {"reviewer", "reviewer_id"}}
        for row in scorecard.get("reviewer_scores", [])
    ]
    return scrubbed


def calibrate(reviewer_a: Sequence[Mapping], reviewer_b: Sequence[Mapping], tolerance: float = 1.0) -> dict:
    """Two-reviewer calibration: report every dimension outside tolerance."""
    by_dimension = {row["dimension"]: float(row["score"]) for row in reviewer_a}
    disagreements = []
    for row in reviewer_b:
        name = row["dimension"]
        if name not in by_dimension:
            disagreements.append({"dimension": name, "note": "missing from reviewer A"})
            continue
        delta = abs(by_dimension[name] - float(row["score"]))
        if delta > tolerance:
            disagreements.append({"dimension": name, "a": by_dimension[name], "b": float(row["score"]), "delta": delta})
    return {"ok": not disagreements, "disagreements": disagreements, "tolerance": tolerance}
