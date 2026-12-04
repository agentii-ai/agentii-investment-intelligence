#!/usr/bin/env python3
"""Spec 067 US2 — deterministic figure checks and effective-source independence.

No model call. Every result carries both values, both sources, a basis, a failure
mode and a content-derived gap id.
"""
from __future__ import annotations

from typing import Any

from validation_ids import gap_id
from verifier_version import compute_verifier_version

TOL = 1e-6


def _result(
    *,
    check_id: str,
    name: str,
    field: str,
    value_a: Any,
    value_b: Any,
    source_a: str | None,
    source_b: str | None,
    population: str,
    n: int,
    status: str,
    failure_mode: str | None,
    evidence: list[str],
    reason: str | None,
    measured_at: str = "unknown",
    period: str = "unknown",
    basis: str = "gold_artifact",
    gold_artifact_ref: str | None = "figure_checks:recomputation",
) -> dict[str, Any]:
    verdict = {"pass": "VERIFIED", "fail": "REFUTED", "thin": "UNVERIFIED",
               "unmeasured": "UNVERIFIED"}[status]
    ticker = source_a or "unknown"
    gid = gap_id(ticker, field, period, failure_mode) if failure_mode else None
    return {
        "check_id": check_id,
        "name": name,
        "field": field,
        "value_a": value_a,
        "value_b": value_b,
        "source_a": source_a,
        "source_b": source_b,
        "population": population,
        "n": n,
        "measured_at": measured_at,
        "check_basis": basis,
        "gold_artifact_ref": gold_artifact_ref,
        "rubric_reason": None,
        "status": status,
        "verdict": verdict,
        "failure_mode": failure_mode,
        "gap_id": gid,
        "mechanism_outcome": "EXECUTED",
        "verifier_version": compute_verifier_version(),
        "evidence": evidence,
        "reason": reason,
    }


def check_value(
    *,
    field: str,
    artifact_value: float | int,
    source_value: float | int,
    source_a: str,
    source_b: str,
    population: str,
    n: int,
    check_id: str | None = None,
    tolerance: float = TOL,
    measured_at: str = "unknown",
    period: str = "unknown",
) -> dict[str, Any]:
    ok = abs(float(artifact_value) - float(source_value)) <= tolerance
    return _result(
        check_id=check_id or "figure.value",
        name=f"Recompute {field}",
        field=field,
        value_a=artifact_value,
        value_b=source_value,
        source_a=source_a,
        source_b=source_b,
        population=population,
        n=n,
        status="pass" if ok else "fail",
        failure_mode=None if ok else "VALUE_MISMATCH",
        evidence=[source_b],
        reason=None if ok else "recomputed value disagrees with the served source",
        measured_at=measured_at,
        period=period,
    )


def check_sum(
    *,
    field: str,
    parts: list[float],
    total: float,
    source_a: str,
    source_b: str,
    population: str,
    n: int,
    tolerance: float = TOL,
    measured_at: str = "unknown",
    period: str = "unknown",
) -> dict[str, Any]:
    return check_value(
        field=field,
        artifact_value=total,
        source_value=sum(parts),
        source_a=source_a,
        source_b=source_b,
        population=population,
        n=n,
        check_id="figure.value",
        tolerance=tolerance,
        measured_at=measured_at,
        period=period,
    )


def check_ratio(
    *,
    field: str,
    numerator: float,
    denominator: float,
    reported: float,
    source_a: str,
    source_b: str,
    population: str,
    n: int,
    tolerance: float = TOL,
    measured_at: str = "unknown",
    period: str = "unknown",
) -> dict[str, Any]:
    computed = numerator / denominator if denominator else float("nan")
    return check_value(
        field=field,
        artifact_value=reported,
        source_value=computed,
        source_a=source_a,
        source_b=source_b,
        population=population,
        n=n,
        check_id="figure.value",
        tolerance=tolerance,
        measured_at=measured_at,
        period=period,
    )


def check_independence(
    *,
    field: str,
    effective_source_count: int,
    source_a: str,
    population: str,
    n: int,
    measured_at: str = "unknown",
    period: str = "unknown",
) -> dict[str, Any]:
    if effective_source_count >= 2:
        return _result(
            check_id="figure.independence",
            name=f"Effective-source independence for {field}",
            field=field,
            value_a=effective_source_count,
            value_b=2,
            source_a=source_a,
            source_b="independence rule: >= 2",
            population=population,
            n=n,
            status="pass",
            failure_mode=None,
            evidence=[f"effective_sources={effective_source_count}"],
            reason=None,
            measured_at=measured_at,
            period=period,
            basis="reference_implementation",
            gold_artifact_ref="figure_checks:effective_source_count",
        )
    return _result(
        check_id="figure.independence",
        name=f"Effective-source independence for {field}",
        field=field,
        value_a=effective_source_count,
        value_b=2,
        source_a=source_a,
        source_b="independence rule: >= 2",
        population=population,
        n=n,
        status="thin",
        failure_mode="INDEPENDENCE_COLLAPSE",
        evidence=[f"effective_sources={effective_source_count}"],
        reason="apparent corroboration collapses to one effective source",
        measured_at=measured_at,
        period=period,
        basis="reference_implementation",
        gold_artifact_ref="figure_checks:effective_source_count",
    )


__all__ = ["check_value", "check_sum", "check_ratio", "check_independence"]
