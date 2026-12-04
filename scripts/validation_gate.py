#!/usr/bin/env python3
"""Spec 067 validation gate — deterministic, zero-LLM orchestration.

This is the one call the nine skills make. It reuses `g1_gate.check_artifact_full`
for the existing pins/claims/lookahead rules and adds the evidence-discipline
fields: check basis, failure taxonomy, gap id, verifier version, source evidence,
source-set audit, figure checks and the decision record.

Exit codes: 0 = all checks pass, 1 = a check failed (deliverable withheld),
2 = usage/input error.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import g1_gate  # noqa: E402
from count_report import check_gate_result  # noqa: E402
from figure_checks import (  # noqa: E402
    check_independence,
    check_ratio,
    check_sum,
    check_value,
)
from source_set_audit import SourceRecord, audit_sources  # noqa: E402
from temporal_checks import check_8k_period, select_period_mention  # noqa: E402
from validation_ids import decision_id_for, gap_id  # noqa: E402
from verifier_version import assert_frozen, compute_verifier_version  # noqa: E402


def recount_claims(claims: list[dict[str, Any]]) -> dict[str, int]:
    return g1_gate.recount_claims(claims)


def check_claim_counts(fm: dict[str, Any]) -> list[str]:
    return g1_gate.check_claim_counts(fm)


_FAILURE_BY_PREFIX = (
    ("missing pin", "REF_MISSING"),
    ("missing field", "REF_MISSING"),
    ("LOOKAHEAD_VIOLATION", "TEMPORAL_MISATTRIBUTION"),
    ("UNFRAMED_REFERENCE", "CITATION_MISSING"),
    ("CITATION_MISSING", "CITATION_MISSING"),
    ("VALUE_MISMATCH", "VALUE_MISMATCH"),
    ("DATA_QUALITY_BLOCKING", "VALUE_MISMATCH"),
    ("SCHEMA_MISMATCH", "VALUE_MISMATCH"),
    ("CONSTITUTION_BREACH", "VALUE_MISMATCH"),
    ("VALUE_IMPLAUSIBLE", "VALUE_MISMATCH"),
    ("MARKET_DATA_ALLOWLIST", "VALUE_MISMATCH"),
    ("SECTOR_NATIVE_MISSING", "REF_MISSING"),
    ("ANTI_ANCHORING_VIOLATION", "TEMPORAL_MISATTRIBUTION"),
)


def _failure_mode(problem: str) -> str:
    for prefix, mode in _FAILURE_BY_PREFIX:
        if problem.startswith(prefix):
            return mode
    return "UNCLASSIFIED"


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
    basis: str = "reference_implementation",
    gold_artifact_ref: str | None = "validation_gate:g1_gate.py",
    mechanism_outcome: str = "EXECUTED",
) -> dict[str, Any]:
    verdict = {"pass": "VERIFIED", "fail": "REFUTED", "thin": "UNVERIFIED",
               "unmeasured": "UNVERIFIED"}[status]
    gid = gap_id(
        str(source_a or "unknown"),
        field,
        period,
        failure_mode,
    ) if failure_mode else None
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
        "mechanism_outcome": mechanism_outcome,
        "verifier_version": compute_verifier_version(),
        "evidence": evidence,
        "reason": reason,
    }


def _check_problem_results(
    artifact: Path,
    problems: list[str],
    version: str,
    *,
    measured_at: str = "unknown",
    period: str = "unknown",
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for index, problem in enumerate(problems):
        mode = _failure_mode(problem)
        if problem.startswith(("missing pin", "missing field")) and ":" in problem:
            field = problem.split(":", 1)[1].strip()
        elif ":" in problem:
            field = problem.split(":", 1)[1].strip().split("=", 1)[0].split()[0][:48]
        else:
            field = "artifact"
        value_a: Any = str(artifact)
        value_b: Any = None
        if "=" in problem and "recomputes to" in problem:
            try:
                value_a = problem.split("=", 1)[1].split(" but", 1)[0].strip()
                value_b = problem.split("recomputes to", 1)[1].strip().split(" ", 1)[0]
            except (IndexError, ValueError):
                pass
        results.append(
            _result(
                check_id=f"g1.{field}.{index}",
                name=f"g1 gate: {field}",
                field=field,
                value_a=value_a,
                value_b=value_b,
                source_a=artifact.name,
                source_b="claims[]" if "recomputes to" in problem else "g1_gate.check_artifact_full",
                population="one artifact",
                n=1,
                status="fail",
                failure_mode=mode,
                evidence=[problem],
                reason=problem,
                measured_at=measured_at,
                period=period,
                mechanism_outcome="EXECUTED",
            )
        )
    return results


def _source_evidence_result(
    evidence: dict[str, Any],
    *,
    current_hash: str | None = None,
    ticker: str = "unknown",
    measured_at: str = "unknown",
    period: str | None = None,
) -> dict[str, Any]:
    required = ("publication_date", "retrieval_date", "data_as_of", "rule_version",
                "canonical_url", "content_hash", "snapshot_ref")
    missing = [key for key in required if evidence.get(key) in (None, "")]
    gap_period = period or str(evidence.get("data_as_of") or "unknown")
    if missing:
        return _result(
            check_id="source_evidence.complete",
            name="Source evidence completeness",
            field="source_evidence",
            value_a=", ".join(missing),
            value_b=None,
            source_a=ticker,
            source_b=evidence.get("canonical_url"),
            population="one checked figure",
            n=1,
            status="thin",
            failure_mode="SOURCE_VERSION_MISMATCH",
            evidence=[f"missing: {', '.join(missing)}"],
            reason="source version or snapshot is missing",
            measured_at=measured_at,
            period=gap_period,
            basis="gold_artifact",
            gold_artifact_ref="contracts/source-evidence.schema.json",
        )
    if current_hash is not None and evidence.get("content_hash") != current_hash:
        return _result(
            check_id="source_evidence.hash",
            name="Source snapshot hash",
            field="content_hash",
            value_a=evidence.get("content_hash"),
            value_b=current_hash,
            source_a=ticker,
            source_b=evidence.get("canonical_url"),
            population="one checked figure",
            n=1,
            status="fail",
            failure_mode="SOURCE_VERSION_MISMATCH",
            evidence=[evidence.get("snapshot_ref") or "snapshot"],
            reason="snapshot hash no longer matches the source",
            measured_at=measured_at,
            period=gap_period,
            basis="gold_artifact",
            gold_artifact_ref="contracts/source-evidence.schema.json",
        )
    return _result(
        check_id="source_evidence.complete",
        name="Source evidence completeness",
        field="source_evidence",
        value_a="complete",
        value_b="complete",
        source_a=ticker,
        source_b=evidence.get("canonical_url"),
        population="one checked figure",
        n=1,
        status="pass",
        failure_mode=None,
        evidence=[evidence.get("snapshot_ref") or "snapshot"],
        reason=None,
        measured_at=measured_at,
        period=gap_period,
        basis="gold_artifact",
        gold_artifact_ref="contracts/source-evidence.schema.json",
    )


def _measured_at(fm: dict[str, Any]) -> str:
    return str(fm.get("measured_at") or fm.get("as_of") or "unknown")


def _period_key(fm: dict[str, Any]) -> str:
    period = fm.get("period")
    if isinstance(period, dict):
        if period.get("period_key") or period.get("item"):
            return str(period.get("period_key") or period.get("item"))
        mentions = period.get("mentions")
        if isinstance(mentions, list):
            for mention in mentions:
                if isinstance(mention, dict) and mention.get("period_key"):
                    return str(mention["period_key"])
    return "unknown"


def _vacuous(
    *,
    check_id: str,
    name: str,
    field: str,
    population: str,
    reason: str,
    measured_at: str,
    period: str,
    gold_artifact_ref: str,
    basis: str = "reference_implementation",
) -> dict[str, Any]:
    return _result(
        check_id=check_id,
        name=name,
        field=field,
        value_a=None,
        value_b=None,
        source_a=None,
        source_b=None,
        population=population,
        n=0,
        status="unmeasured",
        failure_mode="REF_MISSING",
        evidence=[],
        reason=reason,
        measured_at=measured_at,
        period=period,
        basis=basis,
        gold_artifact_ref=gold_artifact_ref,
        mechanism_outcome="VACUOUS",
    )


def _source_set_result(
    source_set: list[dict[str, Any]] | None,
    *,
    ticker: str,
    measured_at: str,
    period: str,
) -> tuple[dict[str, Any], int | None]:
    if source_set is None:
        return _vacuous(
            check_id="source_set.audit",
            name="Source-set audit",
            field="effective_source_count",
            population="sources presented to the run",
            reason="source set not provided",
            measured_at=measured_at,
            period=period,
            gold_artifact_ref="source_set_audit.audit_sources",
        ), None
    records = [SourceRecord.from_mapping(row) for row in source_set]
    audit = audit_sources(records)
    status = "pass" if audit.retained_count else "thin"
    return _result(
        check_id="source_set.audit",
        name="Source-set audit",
        field="effective_source_count",
        value_a=audit.retained_count,
        value_b=audit.effective_source_count,
        source_a=ticker,
        source_b="source_set_audit.audit_sources",
        population="sources presented to the run",
        n=audit.input_count,
        status=status,
        failure_mode=None if audit.retained_count else "SOURCE_SET_DROP",
        evidence=[json.dumps(audit.as_dict(audited_at=measured_at), sort_keys=True)],
        reason=None if audit.retained_count else "all sources dropped",
        measured_at=measured_at,
        period=period,
        basis="reference_implementation",
        gold_artifact_ref="source_set_audit.audit_sources",
    ), audit.effective_source_count


def _figure_results(
    fm: dict[str, Any],
    *,
    ticker: str,
    measured_at: str,
    period: str,
    audited_effective_sources: int | None,
) -> list[dict[str, Any]]:
    figures = fm.get("figures")
    if not isinstance(figures, list) or not figures:
        return [
            _vacuous(
                check_id="figure.value", name="Figure value recomputation",
                field="figure", population="declared figures",
                reason="no figures declared", measured_at=measured_at, period=period,
                gold_artifact_ref="figure_checks:recomputation", basis="gold_artifact",
            ),
            _vacuous(
                check_id="figure.independence", name="Effective-source independence",
                field="figure", population="declared figures",
                reason="no figures declared", measured_at=measured_at, period=period,
                gold_artifact_ref="figure_checks:effective_source_count",
            ),
        ]

    results: list[dict[str, Any]] = []
    for index, figure in enumerate(figures):
        if not isinstance(figure, dict):
            results.append(_vacuous(
                check_id="figure.value", name="Figure value recomputation",
                field=f"figures[{index}]", population="declared figures",
                reason="figure entry is not an object", measured_at=measured_at,
                period=period, gold_artifact_ref="figure_checks:recomputation",
                basis="gold_artifact",
            ))
            continue
        field = str(figure.get("field") or f"figures[{index}]")
        figure_period = str(figure.get("period") or period)
        try:
            if "parts" in figure:
                result = check_sum(
                    field=field,
                    parts=[float(v) for v in figure["parts"]],
                    total=float(figure["artifact_value"]),
                    source_a=str(figure.get("source_a") or ticker),
                    source_b=str(figure.get("source_b") or "source"),
                    population=str(figure.get("population") or "one figure"),
                    n=int(figure.get("n") or len(figure["parts"])),
                    measured_at=measured_at,
                    period=figure_period,
                )
            elif {"numerator", "denominator", "reported"} <= set(figure):
                result = check_ratio(
                    field=field,
                    numerator=float(figure["numerator"]),
                    denominator=float(figure["denominator"]),
                    reported=float(figure["reported"]),
                    source_a=str(figure.get("source_a") or ticker),
                    source_b=str(figure.get("source_b") or "source"),
                    population=str(figure.get("population") or "one figure"),
                    n=int(figure.get("n") or 1),
                    measured_at=measured_at,
                    period=figure_period,
                )
            else:
                result = check_value(
                    field=field,
                    artifact_value=float(figure["artifact_value"]),
                    source_value=float(figure["source_value"]),
                    source_a=str(figure.get("source_a") or ticker),
                    source_b=str(figure.get("source_b") or "source"),
                    population=str(figure.get("population") or "one figure"),
                    n=int(figure.get("n") or 1),
                    measured_at=measured_at,
                    period=figure_period,
                )
        except (KeyError, TypeError, ValueError):
            result = _vacuous(
                check_id="figure.value", name="Figure value recomputation",
                field=field, population="declared figures",
                reason="figure lacks artifact_value/source_value or a supported recomputation",
                measured_at=measured_at, period=figure_period,
                gold_artifact_ref="figure_checks:recomputation", basis="gold_artifact",
            )
        results.append(result)

        reported_effective = figure.get("effective_source_count")
        if audited_effective_sources == 0:
            # The source-set audit found no usable source. A figure cannot outvote it.
            effective = 0
        elif reported_effective is not None and audited_effective_sources is not None:
            effective = min(int(reported_effective), audited_effective_sources)
        elif reported_effective is not None:
            effective = int(reported_effective)
        else:
            effective = audited_effective_sources
        if effective is None:
            results.append(_vacuous(
                check_id="figure.independence", name="Effective-source independence",
                field=field, population="one figure",
                reason="effective source count is unavailable", measured_at=measured_at,
                period=figure_period,
                gold_artifact_ref="figure_checks:effective_source_count",
            ))
        else:
            results.append(check_independence(
                field=field,
                effective_source_count=int(effective),
                source_a=str(figure.get("source_a") or ticker),
                population=str(figure.get("population") or "one figure"),
                n=int(figure.get("n") or 1),
                measured_at=measured_at,
                period=figure_period,
            ))

        evidence = figure.get("source_evidence")
        if isinstance(evidence, dict):
            results.append(_source_evidence_result(
                evidence,
                ticker=str(figure.get("source_a") or ticker),
                measured_at=measured_at,
                period=figure_period,
            ))
        else:
            results.append(_vacuous(
                check_id="source_evidence.complete",
                name="Source evidence completeness",
                field=f"figures[{index}].source_evidence",
                population="one checked figure",
                reason="figure does not carry its own source evidence",
                measured_at=measured_at,
                period=figure_period,
                gold_artifact_ref="contracts/source-evidence.schema.json",
                basis="gold_artifact",
            ))
    return results


def _temporal_result(
    fm: dict[str, Any],
    *,
    ticker: str,
    measured_at: str,
    period: str,
) -> dict[str, Any]:
    block = fm.get("period")
    if not isinstance(block, dict) or not block:
        return _vacuous(
            check_id="temporal.period", name="Page-period selection",
            field="period", population="period mentions on one page",
            reason="no period block declared", measured_at=measured_at,
            period=period, gold_artifact_ref="temporal_checks:select_period_mention",
        )

    form = str(block.get("form_type") or "")
    form_rule = form.upper().replace("-", "")
    if form_rule.startswith(("8K", "5.02", "7.01", "6K")):
        outcome = check_8k_period(
            form,
            item=block.get("item"),
            has_fiscal_period=bool(block.get("has_fiscal_period")),
        )
        status = str(outcome["status"])
        return _result(
            check_id="temporal.period",
            name="8-K item / fiscal-period rule",
            field="period",
            value_a=form,
            value_b=block.get("item"),
            source_a=ticker,
            source_b="temporal_checks:check_8k_period",
            population="one filing item",
            n=1,
            status=status,
            failure_mode=None if status == "pass" else "TEMPORAL_MISATTRIBUTION",
            evidence=[str(outcome.get("reason") or "8-K period rule")],
            reason=outcome.get("reason"),
            measured_at=measured_at,
            period=str(block.get("item") or period),
            basis="reference_implementation",
            gold_artifact_ref="temporal_checks:check_8k_period",
        )

    selected = select_period_mention(
        block.get("mentions") or [],
        period_role=block.get("period_role"),
        bound=block.get("bound"),
    )
    if selected is None:
        return _vacuous(
            check_id="temporal.period", name="Page-period selection",
            field="period", population="period mentions on one page",
            reason="no role or bound mention selects exactly one period",
            measured_at=measured_at, period=period,
            gold_artifact_ref="temporal_checks:select_period_mention",
        )
    return _result(
        check_id="temporal.period",
        name="Page-period selection",
        field="period",
        value_a=selected.get("period_key"),
        value_b=selected.get("role"),
        source_a=str(selected.get("page_no") or ticker),
        source_b=str(selected.get("source_quote") or "page period"),
        population="period mentions on one page",
        n=1,
        status="pass",
        failure_mode=None,
        evidence=[str(selected.get("source_quote") or "page period")],
        reason=None,
        measured_at=measured_at,
        period=str(selected.get("period_key") or period),
        basis="reference_implementation",
        gold_artifact_ref="temporal_checks:select_period_mention",
    )


def run_gate(
    artifact: Path,
    *,
    source_evidence: dict[str, Any] | list[dict[str, Any]] | None = None,
    current_hash: str | None = None,
    source_set: list[dict[str, Any]] | None = None,
    expected_verifier_version: str | None = None,
) -> dict[str, Any]:
    """Run the full gate and return a JSON-ready result."""
    version = assert_frozen(expected_verifier_version)
    if not artifact.is_file():
        results = [
            _result(
                check_id="gate.artifact",
                name="Artifact exists",
                field="artifact",
                value_a=str(artifact),
                value_b=None,
                source_a=str(artifact),
                source_b=None,
                population="one artifact",
                n=1,
                status="unmeasured",
                failure_mode="REF_MISSING",
                evidence=[],
                reason="artifact not found",
                mechanism_outcome="VACUOUS",
            )
        ]
        return {
            "artifact": str(artifact),
            "verifier_version": version,
            "results": results,
            "all_passed": False,
            "withheld": True,
        }

    problems: list[str] = []
    try:
        text = artifact.read_text(encoding="utf-8")
        fm = g1_gate.parse_frontmatter_strict(text)
        problems += g1_gate.check_artifact_full(artifact)
        problems += check_claim_counts(fm)
    except g1_gate.FrontmatterError:
        problems += g1_gate.describe_frontmatter_problems(
            artifact.read_text(encoding="utf-8"), where=artifact.name
        )
        fm = {}

    measured_at = _measured_at(fm)
    period = _period_key(fm)
    ticker = str(fm.get("ticker") or "unknown")

    results = _check_problem_results(
        artifact, problems, version, measured_at=measured_at, period=period
    )
    if not problems:
        declared = fm.get("facts_count")
        results.append(
            _result(
                check_id="g1.artifact",
                name="g1 deterministic artifact gate",
                field="artifact",
                value_a="clean",
                value_b="clean",
                source_a=artifact.name,
                source_b="g1_gate.check_artifact_full",
                population="one artifact",
                n=1,
                status="pass",
                failure_mode=None,
                evidence=["g1_gate.check_artifact_full"],
                reason=None,
                measured_at=measured_at,
                period=period,
                mechanism_outcome="EXECUTED",
            )
        )
        if declared is not None:
            results.append(
                _result(
                    check_id="check45.counts",
                    name="Check 45 — recomputed claim counts",
                    field="facts_count",
                    value_a=declared,
                    value_b=recount_claims(fm.get("claims") or []).get("facts_count"),
                    source_a=artifact.name,
                    source_b="claims[]",
                    population="claims[] in one artifact",
                    n=len(fm.get("claims") or []),
                    status="pass",
                    failure_mode=None,
                    evidence=["claims[] recomputation"],
                    reason=None,
                    measured_at=measured_at,
                    period=period,
                    basis="gold_artifact",
                    gold_artifact_ref="claims[]",
                )
            )

    evidence_payload = source_evidence
    if evidence_payload is None:
        evidence_payload = fm.get("source_evidence")
    evidences = evidence_payload if isinstance(evidence_payload, list) else (
        [evidence_payload] if isinstance(evidence_payload, dict) else []
    )
    if evidences:
        for evidence in evidences:
            results.append(_source_evidence_result(
                evidence,
                current_hash=current_hash,
                ticker=ticker,
                measured_at=measured_at,
                period=period,
            ))
    else:
        results.append(_vacuous(
            check_id="source_evidence.complete",
            name="Source evidence completeness",
            field="source_evidence",
            population="source evidence records",
            reason="source evidence not provided",
            measured_at=measured_at,
            period=period,
            gold_artifact_ref="contracts/source-evidence.schema.json",
            basis="gold_artifact",
        ))

    source_set_payload = source_set
    if source_set_payload is None:
        source_set_payload = fm.get("sources")
    if not isinstance(source_set_payload, list):
        source_set_payload = None
    audit_result, effective_sources = _source_set_result(
        source_set_payload,
        ticker=ticker,
        measured_at=measured_at,
        period=period,
    )
    results.append(audit_result)
    results.extend(_figure_results(
        fm,
        ticker=ticker,
        measured_at=measured_at,
        period=period,
        audited_effective_sources=effective_sources,
    ))
    results.append(_temporal_result(
        fm,
        ticker=ticker,
        measured_at=measured_at,
        period=period,
    ))

    count_problems: list[str] = []
    for item in results:
        count_problems.extend(check_gate_result(item))
    if count_problems:
        # A malformed internal result is a gate defect, not a check that can be
        # calibrated as a fixture; fail loudly instead of emitting an uncalibrated
        # `count.report` check id.
        raise ValueError(
            "gate produced a non-atomic count record: " + "; ".join(count_problems)
        )

    withheld = any(r["verdict"] == "REFUTED" for r in results)
    return {
        "artifact": str(artifact),
        "verifier_version": version,
        "results": results,
        "all_passed": not withheld and all(r["verdict"] != "UNVERIFIED" for r in results),
        "withheld": withheld,
    }


EDGE_TYPES = {"CAUSED", "INFLUENCED", "PRECEDENT_FOR"}

#: Every check id the gate can emit, with its calibration fixture pair.
#: The calibration meta-test reads this map; a missing pair fails CI.
CHECK_REGISTRY: dict[str, dict[str, str]] = {
    "g1.artifact": {
        "positive": "tests/fixtures/067/gate/positive/clean.md",
        "negative": "tests/fixtures/067/gate/negative/facts_count_mismatch.md",
    },
    "check45.counts": {
        "positive": "tests/fixtures/067/gate/positive/clean.md",
        "negative": "tests/fixtures/067/gate/negative/facts_count_mismatch.md",
    },
    "figure.value": {
        "positive": "tests/fixtures/067/gate/positive/clean.md",
        "negative": "tests/fixtures/067/gate/negative/figure_mismatch.md",
    },
    "figure.independence": {
        "positive": "tests/fixtures/067/gate/positive/clean.md",
        "negative": "tests/fixtures/067/gate/negative/figure_single_source.md",
    },
    "temporal.period": {
        "positive": "tests/fixtures/067/gate/positive/clean.md",
        "negative": "tests/fixtures/067/gate/negative/temporal_5_02.md",
    },
    "source_evidence.complete": {
        "positive": "tests/fixtures/067/source/positive/complete.json",
        "negative": "tests/fixtures/067/source/negative/missing_version.json",
    },
    "source_set.audit": {
        "positive": "tests/fixtures/067/source/positive/source_set.json",
        "negative": "tests/fixtures/067/source/negative/source_set_empty.json",
    },
}


def validate_edges(edges: list[dict[str, Any]]) -> list[str]:
    problems = []
    for edge in edges:
        if edge.get("edge_type") not in EDGE_TYPES:
            problems.append(f"unlisted edge_type: {edge.get('edge_type')!r}")
    return problems


def write_decision_record(
    path: Path,
    node: dict[str, Any],
    edges: list[dict[str, Any]] | None = None,
    *,
    prov_path: Path | None = None,
) -> None:
    """Append one decision node and its edges as NDJSON.

    The id is content-derived and checked here, not trusted from the caller.
    An unlisted edge type raises on this write path; a decision with no outgoing
    causal edge gets an explicit `cause_not_recorded` marker.
    """
    edges = edges or []
    problems = validate_edges(edges)
    if problems:
        raise ValueError("; ".join(problems))

    required = ("run_id", "category", "scenario", "reasoning", "outcome",
                "valid_at", "recorded_at")
    missing = [key for key in required if not node.get(key)]
    if missing:
        raise ValueError(f"decision node missing: {', '.join(missing)}")
    expected_id = decision_id_for(
        category=str(node["category"]),
        scenario=str(node["scenario"]),
        reasoning=str(node["reasoning"]),
        outcome=str(node["outcome"]),
        confidence=node.get("confidence"),
        valid_at=str(node["valid_at"]),
        period_ids=node.get("period_ids") or [],
        evidence_ids=node.get("evidence_ids") or [],
    )
    supplied = node.get("decision_id")
    if supplied is not None and supplied != expected_id:
        raise ValueError(
            f"decision_id {supplied!r} does not match canonical id {expected_id!r}"
        )
    node = {**node, "decision_id": expected_id}

    has_cause = any(edge.get("source") == expected_id for edge in edges)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "decision", **node}, sort_keys=True) + "\n")
        for edge in edges:
            fh.write(json.dumps({"type": "edge", **edge}, sort_keys=True) + "\n")
        if not has_cause:
            fh.write(json.dumps({
                "type": "cause_not_recorded",
                "decision_id": expected_id,
            }, sort_keys=True) + "\n")

    if prov_path is not None:
        import prov_o  # local import keeps this module importable during bootstrap

        graph = prov_o.export_decision_graph(
            [node], edges, run_id=str(node.get("run_id") or "unknown")
        )
        prov_path.parent.mkdir(parents=True, exist_ok=True)
        prov_path.write_text(
            json.dumps(graph, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )


def convergence_from_converge(
    result: dict[str, Any],
    *,
    round_count: int = 1,
    settling_evidence: list[str] | None = None,
) -> dict[str, Any]:
    """Adapt ``converge.run()``'s status dict to the 067 ConvergenceRecord.

    ``converge.py`` currently reports stale/invalidated gaps; it does not carry a
    round ceiling, so ``ceiling_hit`` is false here and a caller that has a ceiling
    must set it explicitly.
    """
    status = result.get("status")
    settled = status == "converged"
    return convergence_record(
        round_count=round_count,
        settled=settled,
        last_change=None if settled else str(status),
        ceiling_hit=False,
        settling_evidence=settling_evidence or (
            ["no convergent findings"] if settled else [f"converge status: {status}"]
        ),
    )


def convergence_record(
    *,
    round_count: int,
    settled: bool,
    last_change: str | None,
    ceiling_hit: bool,
    settling_evidence: list[str] | None = None,
) -> dict[str, Any]:
    if settled and ceiling_hit:
        raise ValueError("settled and ceiling_hit cannot both be true")
    return {
        "round_count": round_count,
        "settled": settled,
        "last_change": last_change,
        "ceiling_hit": ceiling_hit,
        "decision_id_set_hash": None,
        "settling_evidence": settling_evidence or [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Spec 067 deterministic validation gate")
    parser.add_argument("--artifact", required=True, help="artifact .md file to check")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--source-evidence", help="JSON file with source evidence")
    parser.add_argument("--current-hash", help="current SHA-256 of the source bytes")
    parser.add_argument("--source-set", help="JSON file with source records")
    parser.add_argument("--verifier-version", help="expected verifier version")
    args = parser.parse_args(argv)

    source_evidence = None
    if args.source_evidence:
        source_evidence = json.loads(Path(args.source_evidence).read_text(encoding="utf-8"))
    source_set = None
    if args.source_set:
        source_set = json.loads(Path(args.source_set).read_text(encoding="utf-8"))

    try:
        result = run_gate(
            Path(args.artifact),
            source_evidence=source_evidence,
            current_hash=args.current_hash,
            source_set=source_set,
            expected_verifier_version=args.verifier_version,
        )
    except RuntimeError as exc:
        print(f"G1 ERROR — {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for item in result["results"]:
            mark = "✓" if item["verdict"] == "VERIFIED" else "✗"
            print(f"{mark} {item['check_id']}: {item['verdict']} {item.get('reason') or ''}")
    return 0 if not result["withheld"] else 1


if __name__ == "__main__":
    sys.exit(main())
