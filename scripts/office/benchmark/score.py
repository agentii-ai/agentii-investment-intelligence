"""Aggregate scorecards into the benchmark Aggregate record (FR-146–FR-147)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Mapping

from ..paths import UsageError

CATEGORIES = {"pe_workflow": "pe", "ic_deck": "ic"}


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


def aggregate(
    scorecards: Iterable[Mapping],
    *,
    suite_version: str = "1.0.0",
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
            "pe_workflow" if task_id.startswith("pe-") else "ic_deck" if task_id.startswith("ic-") else ""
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
    payload = {
        "suite_version": suite_version,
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


def score_results(results_dir: str | Path, out: str | Path) -> dict:
    cards = load_scorecards(results_dir)
    if not cards:
        raise UsageError("no scorecards found")
    document = aggregate(cards)
    destination = Path(out)
    destination.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return {"scorecard": str(destination), "aggregate": document}
