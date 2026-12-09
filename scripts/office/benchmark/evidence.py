"""Regenerate the published benchmark evidence from the suite and scorecards.

`benchmark run --reference` writes scorecards; this step derives gate-b.json,
reference-set.json and the coverage fields in one place so the published record
cannot drift from the scorecards by hand-editing.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..paths import UsageError
from . import report, runner, score


def _suite_tasks(suite_path: Path) -> list[dict]:
    suite = runner.load_document(suite_path)
    runner.validate_document(suite, "suite")
    tasks = []
    for reference in suite.get("tasks") or []:
        task_path = (suite_path.parent / reference) if not Path(reference).is_absolute() else Path(reference)
        tasks.append(runner.load_document(task_path))
    return tasks


def _data_room_documents(suite_path: Path) -> int:
    root = suite_path.parent / "data-rooms"
    return sum(1 for path in root.glob("*/*.md") if path.is_file())


def _load_existing(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def build(suite_path: str | Path, results_dir: str | Path) -> dict:
    suite = Path(suite_path)
    if not suite.is_absolute():
        candidate = runner.benchmark_root() / suite
        suite = candidate if candidate.is_file() else Path.cwd() / suite
    if not suite.is_file():
        raise UsageError(f"suite not found: {suite_path}")
    validation = runner.validate_suite(suite)
    if not validation["ok"]:
        raise UsageError("suite invalid: " + "; ".join(validation["errors"]))
    results = Path(results_dir)
    cards = score.load_scorecards(results)
    if not cards:
        raise UsageError("no scorecards found; run `benchmark run --reference` first")
    tasks = _suite_tasks(suite)
    suite_document = runner.load_document(suite)
    aggregate = score.aggregate(
        cards,
        suite_version=str(suite_document.get("version") or "1.0.0"),
        suite_tasks=len(tasks),
    )
    runner.validate_document(aggregate, "aggregate")

    gate_b = {
        "gate": "B",
        "suite_valid": runner.validate_suite(suite)["ok"],
        "tasks": len(tasks),
        "pe": sum(1 for task in tasks if task.get("kind") == "pe_workflow"),
        "ic": sum(1 for task in tasks if task.get("kind") == "ic_deck"),
        "pitch": sum(1 for task in tasks if task.get("kind") == "pitch_deck"),
        "native_chart_tasks": sum(1 for task in tasks if task.get("native_chart")),
        "data_rooms": len(runner.load_document(suite).get("data_rooms") or []),
        "data_room_documents": _data_room_documents(suite),
        "templates": len(runner.load_document(suite).get("templates") or []),
        "reference_checks": sum(len(card.get("deterministic_checks") or []) for card in cards),
        "reference_all_pass": all(card.get("status") == "pass" for card in cards),
        "cost_regression_status": aggregate["cost_regression_status"],
        "caveats": [
            (
                f"Reference subset: {aggregate['coverage']['tasks_scored']}/{len(tasks)} tasks; not an agent benchmark."
                if aggregate["run_type"] == "reference_only"
                else f"Run type {aggregate['run_type']}: {aggregate['coverage']['tasks_scored']}/{len(tasks)} tasks scored."
            ),
            (
                "SC-024 requires the full task run."
                if aggregate["sc024"] == "not_run"
                else "SC-024 measured on a full agent run; see scorecard.json for score and cost."
            ),
        ],
        "reference_tasks": aggregate["coverage"]["tasks_scored"],
        "run_type": aggregate["run_type"],
        "coverage": (
            f"{aggregate['coverage']['tasks_scored']}/{aggregate['coverage']['suite_tasks']}"
            if aggregate["coverage"]["suite_tasks"]
            else str(aggregate["coverage"]["tasks_scored"])
        ),
        "sc024": aggregate["sc024"],
    }
    previous = _load_existing(results / "reference-set.json")
    scored = aggregate["coverage"]["tasks_scored"]
    selection = (
        f"Full reference sweep: all {scored} suite tasks; deterministic checks only."
        if scored >= len(tasks)
        else (previous.get("selection") or "Representative reference subset.")
    )
    reference_set = {
        "suite": runner.load_document(suite).get("id"),
        "suite_version": str(runner.load_document(suite).get("version")),
        "suite_tasks": len(tasks),
        "reference_tasks": scored,
        "selection": selection,
        "task_ids": sorted(str(card["task_id"]) for card in cards),
        "caveats": ([
            "Each deliverable is built by the Office kernel from the workflow fixture or from the deck plan for the task's deliverable class; pitch tasks share the 10-minute plan (the lightning task uses the 8-minute plan), so the run validates the deterministic checks and the kernel, not task-specific content or agent reasoning.",
            "Task-specific reference answers live in benchmarks/073/answers/<task>.md and are reviewed by humans, not scored by the runner.",
        ] + (
            [f"SC-024 is not_run until a full {len(tasks)}-task agent run is scored with the task rubric; the reference score is not an agent benchmark score."]
            if aggregate["sc024"] == "not_run"
            else []
        )),
        "run_type": aggregate["run_type"].replace("_", "-"),
        "coverage": gate_b["coverage"],
        "sc024": aggregate["sc024"],
    }

    (results / "scorecard.json").write_text(json.dumps(aggregate, indent=2) + "\n", encoding="utf-8")
    (results / "report.md").write_text(report.render_report(aggregate, cards), encoding="utf-8")
    (results / "gate-b.json").write_text(json.dumps(gate_b, indent=2) + "\n", encoding="utf-8")
    (results / "reference-set.json").write_text(json.dumps(reference_set, indent=2) + "\n", encoding="utf-8")
    return {"aggregate": aggregate, "gate_b": gate_b, "reference_set": reference_set, "tasks": len(tasks)}
