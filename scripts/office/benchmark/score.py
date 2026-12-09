"""Aggregate scorecards into the benchmark Aggregate record (FR-146–FR-147)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Mapping

from ..paths import UsageError

CATEGORIES = {"pe_workflow": "pe", "ic_deck": "ic", "pitch_deck": "pitch"}


def load_scorecards(results_dir: str | Path) -> list[dict]:
    directory = Path(results_dir)
    if not directory.is_dir():
        raise UsageError(f"results directory not found: {directory}")
    cards = []
    for path in sorted(directory.rglob("*.scorecard.json")):
        try:
            cards.append(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError as exc:
            raise UsageError(f"{path.name}: invalid scorecard JSON") from exc
    return cards


def _card_run_type(card: Mapping) -> str:
    explicit = card.get("run_type")
    if explicit in {"agent", "reference_only"}:
        return str(explicit)
    if any(str(caveat).startswith("Reference-only run:") for caveat in card.get("caveats") or []):
        return "reference_only"
    return "agent"


def suite_coverage(suite: str | Path | None) -> tuple[int | None, str | None]:
    """Return (suite task count, suite version) for an optional suite reference."""
    if suite is None:
        return None, None
    from . import runner

    path = Path(suite)
    if not path.is_absolute():
        candidate = runner.benchmark_root() / path
        path = candidate if candidate.is_file() else Path.cwd() / path
    if not path.is_file():
        raise UsageError(f"suite not found: {suite}")
    document = runner.load_document(path)
    runner.validate_document(document, "suite")
    return len(document.get("tasks") or []), str(document.get("version") or "1.0.0")


def aggregate(
    scorecards: Iterable[Mapping],
    *,
    suite_version: str = "1.0.0",
    suite_tasks: int | None = None,
    baseline_cost: float | None = None,
    threshold: float = 0.10,
) -> dict:
    cards = list(scorecards)
    totals = [float(card.get("total", 0)) for card in cards]
    category_points: dict[str, list[float]] = {}
    failures: list[str] = []
    caveats: list[str] = []
    for card in cards:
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
        category = CATEGORIES.get(kind, "other")
        category_points.setdefault(category, []).append(float(card.get("total", 0)))
        if card.get("status") in {"fail", "blocked", "not_run"}:
            failures.append(f"{card.get('task_id')}: {card.get('status')}")
        caveats.extend(card.get("caveats") or [])
    score = round(sum(totals) / len(totals), 2) if totals else 0.0
    category_scores = {
        name: round(sum(points) / len(points), 2) for name, points in sorted(category_points.items())
    }
    cost = round(sum(float(card.get("cost", 0)) for card in cards), 4)
    time_total = round(sum(float(card.get("time", 0)) for card in cards), 2)
    cache_rates = [float(card.get("cache_hit_rate", 0)) for card in cards]
    turns = sum(int(card.get("turns", 0)) for card in cards)
    if baseline_cost is None:
        regression_status = "no_baseline"
    else:
        regression_status = "fail" if cost > baseline_cost * (1 + threshold) else "pass"
    unique_caveats = sorted(set(caveats))
    reference_caveats = [caveat for caveat in unique_caveats if caveat.startswith("Reference-only run:")]
    if reference_caveats:
        reference_count = sum(
            1
            for card in cards
            if any(str(caveat).startswith("Reference-only run:") for caveat in card.get("caveats") or [])
        )
        unique_caveats = [caveat for caveat in unique_caveats if caveat not in reference_caveats]
        unique_caveats.append(
            f"Reference-only run for {reference_count} task(s): each deliverable was built by the kit "
            "from a workflow fixture or deck plan to prove the objective checks are satisfiable; "
            "agent reasoning is scored separately."
        )

    run_types = {_card_run_type(card) for card in cards}
    run_type = "mixed" if len(run_types) > 1 else (next(iter(run_types)) if run_types else "agent")
    task_ids = {str(card.get("task_id", "")) for card in cards if card.get("task_id")}
    percent = round(100.0 * len(task_ids) / suite_tasks, 1) if suite_tasks else None
    coverage = {"tasks_scored": len(task_ids), "suite_tasks": suite_tasks, "percent": percent}
    sc024 = (
        "measured"
        if run_type == "agent" and suite_tasks is not None and len(task_ids) >= suite_tasks
        else "not_run"
    )
    unique_caveats = [caveat for caveat in unique_caveats if not str(caveat).startswith("SC-024")]
    if sc024 == "not_run":
        if run_type == "reference_only":
            unique_caveats.append(
                "SC-024 is not_run: this kit-built reference run is not an agent benchmark."
            )
        else:
            unique_caveats.append(
                "SC-024 is not_run: the run must be an agent run covering the full declared suite "
                f"({len(task_ids)} scored of {suite_tasks if suite_tasks is not None else 'unknown'} tasks)."
            )
    payload = {
        "suite_version": suite_version,
        "run_type": run_type,
        "coverage": coverage,
        "sc024": sc024,
        "tasks_run": len(cards),
        "score": score,
        "category_scores": category_scores,
        "cost": cost,
        "time": time_total,
        "failures": failures,
        "caveats": unique_caveats,
        "cache_hit_rate": round(sum(cache_rates) / len(cache_rates), 4) if cache_rates else 0.0,
        "turns": turns,
        "cost_regression_status": regression_status,
    }
    if baseline_cost is not None:
        payload["baseline_cost"] = baseline_cost
        payload["cost_regression_threshold"] = threshold
    return payload


def score_results(results_dir: str | Path, out: str | Path, *, suite: str | Path | None = None) -> dict:
    cards = load_scorecards(results_dir)
    if not cards:
        raise UsageError("no scorecards found")
    if suite is not None:
        from . import runner

        validation = runner.validate_suite(suite)
        if not validation["ok"]:
            raise UsageError("suite invalid: " + "; ".join(validation["errors"]))
    suite_tasks, suite_version = suite_coverage(suite)
    document = aggregate(
        cards,
        suite_version=suite_version or "1.0.0",
        suite_tasks=suite_tasks,
    )
    from . import runner

    runner.validate_document(document, "aggregate")
    destination = Path(out)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return {"scorecard": str(destination), "aggregate": document}
