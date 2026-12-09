"""Benchmark report: score, cost, cache, turns, time, failures and caveats."""
from __future__ import annotations

import json
from pathlib import Path

from ..paths import UsageError


def _load(path: Path) -> dict:
    if not path.is_file():
        raise UsageError(f"file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _coverage_line(coverage: dict | None) -> str:
    coverage = coverage or {}
    scored = coverage.get("tasks_scored")
    declared = coverage.get("suite_tasks")
    percent = coverage.get("percent")
    if scored is None:
        return "unknown"
    if declared is None:
        return f"{scored} tasks scored (suite size not declared)"
    return f"{scored} / {declared} tasks ({percent}%)"


def render_report(aggregate: dict, scorecards: list[dict]) -> str:
    lines = [
        "# 073 Office benchmark report",
        "",
        f"- Suite version: {aggregate.get('suite_version')}",
        f"- Run type: {aggregate.get('run_type', 'unknown')}",
        f"- Coverage: {_coverage_line(aggregate.get('coverage'))}",
        f"- SC-024: {aggregate.get('sc024', 'not_run')}",
        f"- Tasks run: {aggregate.get('tasks_run')}",
        f"- Score: {aggregate.get('score')} / 100",
        f"- Cost: ${aggregate.get('cost', 0):.4f}",
        f"- Cache hit rate: {aggregate.get('cache_hit_rate', 0):.0%}",
        f"- Turns: {aggregate.get('turns')}",
        f"- Time: {aggregate.get('time', 0):.0f}s",
        f"- Cost regression: {aggregate.get('cost_regression_status')}",
        "",
        "## Category scores",
        "",
    ]
    for category, value in sorted((aggregate.get("category_scores") or {}).items()):
        lines.append(f"- {category}: {value}")
    lines += ["", "## Failures", ""]
    failures = aggregate.get("failures") or []
    lines.extend([f"- {failure}" for failure in failures] or ["- none"])
    lines += ["", "## Caveats", ""]
    caveats = aggregate.get("caveats") or []
    lines.extend([f"- {caveat}" for caveat in caveats] or ["- none"])
    lines += ["", "## Tasks", "", "| Task | Kind | Total | Cost | Time (s) | Turns | Status |", "|---|---|---:|---:|---:|---:|---|"]
    for card in scorecards:
        task_id = str(card.get("task_id", ""))
        kind = card.get("kind") or (
            "pe_workflow"
            if task_id.startswith("pe-")
            else "ic_deck"
            if task_id.startswith("ic-")
            else "pitch_deck"
            if task_id.startswith("pitch-")
            else ""
        )
        lines.append(
            f"| {task_id} | {kind} | {card.get('total', 0)} | "
            f"{card.get('cost', 0):.4f} | {card.get('time', 0):.0f} | {card.get('turns', 0)} | {card.get('status', '')} |"
        )
    return "\n".join(lines) + "\n"


def report_results(results_dir: str | Path, out: str | Path, *, suite: str | Path | None = None) -> dict:
    directory = Path(results_dir)
    aggregate_path = directory / "scorecard.json"
    if not aggregate_path.is_file():
        raise UsageError("scorecard.json not found; run `benchmark score` first")
    aggregate = _load(aggregate_path)
    cards = []
    for path in sorted(directory.glob("**/*.scorecard.json")):
        if path.name == "scorecard.json":
            continue
        cards.append(_load(path))
    if suite is not None:
        from . import score

        suite_tasks, suite_version = score.suite_coverage(suite)
        aggregate = score.aggregate(
            cards,
            suite_version=suite_version or aggregate.get("suite_version", "1.0.0"),
            suite_tasks=suite_tasks,
        )
    destination = Path(out)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(render_report(aggregate, cards), encoding="utf-8")
    return {"report": str(destination), "tasks": len(cards), "aggregate": aggregate}
