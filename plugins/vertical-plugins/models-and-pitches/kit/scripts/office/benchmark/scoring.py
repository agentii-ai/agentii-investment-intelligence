"""Benchmark scoring for agent deliverables (FR-142/FR-146).

The runner and the reference path share this scorer: deterministic file checks are
run over every declared XLSX/PPTX, metrics are read from `metrics.json`, and any
blind reviewer rows are validated and weighted through `rubric.total`.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping, Sequence

from .. import pptx_check, render as office_render, xlsx_audit
from ..paths import UsageError
from . import checks as ck, rubric

RUBRIC_FALLBACK = {
    "version": "1.1.0",
    "dimensions": [
        {"name": name, "levels": ["0", "1"]}
        for name in (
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
    ],
}


def _workbook_checks(path: Path, native_chart: bool):
    audit = xlsx_audit.audit_workbook(path)
    return ck.workbook_checklist(path, audit=audit, native_chart=native_chart)


def _deck_checks(path: Path, native_chart: bool, render_dir: Path, pitch: bool = False):
    rendered = office_render.render_artifact(path, format="png", out_dir=render_dir)
    result = pptx_check.check_deck(path, render_result=rendered, pitch=pitch)
    return ck.deck_checklist(
        path, gates=result.get("gates"), native_chart=native_chart, pitch=pitch
    )


def score_task(
    task: Mapping,
    outputs: Sequence[str | Path],
    *,
    out_dir: str | Path,
    metrics_path: str | Path | None = None,
    reviewer_scores: Sequence[Mapping] | None = None,
    run_type: str = "agent",
) -> dict:
    """Score one delivered task and write `<task_id>.scorecard.json`."""
    task_id = str(task["id"])
    artifacts = [Path(item) for item in outputs]
    deliverables = set(task.get("deliverables") or [])
    both = "xlsx" in deliverables and "pptx" in deliverables
    checks: list[dict] = []
    for path in artifacts:
        suffix = path.suffix.lower()
        if suffix in {".xlsx", ".xlsm"}:
            checks += ck.suffixed(_workbook_checks(path, bool(task.get("native_chart"))), both, "xlsx")
        elif suffix in {".pptx", ".potx"}:
            render_dir = Path(out_dir) / f"{task_id}-{path.stem}-render"
            checks += ck.suffixed(
                _deck_checks(
                    path,
                    bool(task.get("native_chart")),
                    render_dir,
                    pitch=task.get("kind") == "pitch_deck",
                ),
                both,
                "pptx",
            )
    if not checks:
        raise UsageError(f"{task_id}: no scoreable XLSX/PPTX outputs")

    rows = []
    if reviewer_scores:
        rows = rubric.score_dimensions(task.get("rubric") or RUBRIC_FALLBACK, reviewer_scores)
    reviewer = rubric.total(rows) if rows else {"points": 0.0, "max": 0.0, "percent": 0.0}
    failed = [check["id"] for check in checks if check["status"] not in {"pass", "warn"}]
    warnings = [check["id"] for check in checks if check["status"] == "warn"]
    deterministic = 100.0 if not failed else 0.0
    total = deterministic if not rows else round(0.5 * deterministic + 0.5 * reviewer["percent"] * 100, 2)
    metrics_file = Path(metrics_path) if metrics_path else Path(out_dir) / "metrics.json"
    metrics = {}
    if metrics_file.is_file():
        try:
            metrics = json.loads(metrics_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            metrics = {}
    scorecard = {
        "task_id": task_id,
        "run_type": run_type,
        "deterministic_checks": checks,
        "reviewer_scores": rows,
        "total": total,
        "cost": float(metrics.get("cost", 0.0)),
        "time": float(metrics.get("time", 0.0)),
        "status": "pass" if not failed else "fail",
        "caveats": ([] if rows else ["No blind reviewer scores recorded; total is deterministic-only."])
        + ([] if not warnings else [f"advisory warnings: {', '.join(warnings)}"])
        + ([] if not failed else [f"failed: {', '.join(failed)}"]),
        "cache_hit_rate": float(metrics.get("cache_hit_rate", 0.0)),
        "turns": int(metrics.get("turns", 0)),
    }
    validate(scorecard)
    destination = Path(out_dir) / f"{task_id}.scorecard.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(scorecard, indent=2) + "\n", encoding="utf-8")
    return {"ok": not failed, "task": task_id, "scorecard": str(destination), "checks": checks, "total": total}


def validate(scorecard: Mapping) -> None:
    from .runner import validate_document

    validate_document(scorecard, "task scorecard")
