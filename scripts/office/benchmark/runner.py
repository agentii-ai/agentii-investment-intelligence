"""Benchmark suite loading, validation and isolated execution (FR-147, T167–T181).

The runner is deliberately kit-owned and file-based: a task file, a data room, a firm
template, a reference answer and a rubric. It never imports a proprietary task.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

import jsonschema

from ..paths import UsageError, contracts_dir, kit_root

SCHEMA_NAME = "benchmark.schema.json"
MAX_MINUTES = 90


def benchmark_root() -> Path:
    env = os.environ.get("AGENTII_BENCHMARK_ROOT")
    return Path(env) if env else kit_root() / "benchmarks" / "073"


def _schema() -> dict:
    path = contracts_dir() / SCHEMA_NAME
    if not path.is_file():
        raise UsageError(f"benchmark schema not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def task_hash(path: str | Path) -> str:
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_document(path: str | Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise UsageError(f"benchmark file not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UsageError(f"{path.name}: invalid JSON: {exc}") from exc


def validate_document(payload: Mapping, label: str = "document") -> None:
    try:
        jsonschema.Draft202012Validator(_schema()).validate(payload)
    except jsonschema.ValidationError as exc:
        location = "/".join(str(part) for part in exc.absolute_path) or "<root>"
        raise UsageError(f"{label}: schema violation at {location}: {exc.message}") from exc


def validate_suite(path: str | Path) -> dict:
    """Validate a suite and every task file it names."""
    suite_path = Path(path)
    if not suite_path.is_absolute():
        candidate = benchmark_root() / suite_path
        suite_path = candidate if candidate.is_file() else Path.cwd() / suite_path
    suite = load_document(suite_path)
    errors: list[str] = []
    try:
        validate_document(suite, "suite")
    except UsageError as exc:
        errors.append(str(exc))
    task_ids = list(suite.get("tasks") or [])
    task_dir = suite_path.parent
    for task_ref in task_ids:
        candidate = (task_dir / task_ref) if not Path(task_ref).is_absolute() else Path(task_ref)
        if not candidate.is_file():
            errors.append(f"task missing: {task_ref}")
            continue
        try:
            task = load_document(candidate)
            validate_document(task, task_ref)
            if len(task.get("inputs") or []) < 2:
                errors.append(f"{task_ref}: single-input/toy task rejected")
            answer = suite_path.parent / task.get("reference_answer", "")
            if not answer.is_file():
                errors.append(f"{task_ref}: reference answer missing: {task.get('reference_answer')}")
        except UsageError as exc:
            errors.append(str(exc))
    if len(task_ids) < 100:
        errors.append(f"suite has {len(task_ids)} tasks; the benchmark requires at least 100")
    kinds = {"pe_workflow": 0, "ic_deck": 0, "pitch_deck": 0}
    for task_ref in task_ids:
        candidate = (task_dir / task_ref) if not Path(task_ref).is_absolute() else Path(task_ref)
        if not candidate.is_file():
            continue
        try:
            kind = load_document(candidate).get("kind")
        except UsageError:
            continue
        if kind in kinds:
            kinds[kind] += 1
    for kind, floor in (("pe_workflow", 58), ("ic_deck", 61), ("pitch_deck", 12)):
        if kinds[kind] < floor:
            errors.append(f"suite has {kinds[kind]} {kind} tasks; the benchmark requires at least {floor}")
    return {
        "ok": not errors,
        "suite": suite.get("id"),
        "tasks": len(task_ids),
        "by_kind": kinds,
        "data_rooms": len(suite.get("data_rooms") or []),
        "templates": len(suite.get("templates") or []),
        "errors": errors,
    }


@dataclass
class TaskRun:
    task_id: str
    kind: str
    status: str
    seconds: float
    workdir: str
    outputs: list[str]
    error: str = ""
    cost: float = 0.0
    as_of_ok: bool = True


class _TaskTimeout(Exception):
    pass


AS_OF_LINE = re.compile(
    r"^\s*(?:as[\s_-]*of|date|publication[\s_-]*date)\s*[:=]\s*(\d{4}-\d{2}-\d{2})",
    re.IGNORECASE | re.MULTILINE,
)


def _as_of_violation(task: Mapping, root: Path) -> str:
    cutoff = task.get("as_of_cutoff")
    if not cutoff:
        return ""
    room_dir = root / "data-rooms" / str(task.get("data_room", ""))
    data_room = room_dir / "index.json"
    if data_room.is_file():
        try:
            index = json.loads(data_room.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            index = {}
        room_cutoff = index.get("as_of_cutoff")
        if room_cutoff and str(room_cutoff) > str(cutoff):
            return f"as-of: data room cutoff {room_cutoff} is after task cutoff {cutoff}"
    # The room's documents are the task inputs: any dated document after the
    # cutoff is an input-date violation, not just the index metadata.
    if room_dir.is_dir():
        for path in sorted(room_dir.glob("*.md")):
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for match in AS_OF_LINE.finditer(text):
                value = match.group(1)
                if value > str(cutoff):
                    return f"as-of: {path.name} date {value} is after task cutoff {cutoff}"
    for fixture in task.get("fixtures") or []:
        path = (root / fixture) if not Path(fixture).is_absolute() else Path(fixture)
        if path.suffix != ".json" or not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        for key in ("publication_date", "as_of", "as_of_cutoff"):
            value = payload.get(key) if isinstance(payload, dict) else None
            if value and str(value) > str(cutoff):
                return f"as-of: {fixture} {key} {value} is after task cutoff {cutoff}"
    return ""


def run_task(
    task_path: str | Path,
    *,
    executor: Callable[[dict, Path], Iterable[str]],
    out_dir: Path,
    limit_seconds: float | None = None,
    root_dir: str | Path | None = None,
) -> TaskRun:
    """Run one task in an isolated directory under a hard 90-minute limit.

    The timeout is a real interruption on the main thread (SIGALRM); off the main
    thread it degrades to a post-run check, and the record says which. The task's
    as-of cutoff is checked before the executor runs, and a `metrics.json` cost is
    compared with `cost_budget`.
    """
    task = load_document(task_path)
    validate_document(task, str(task_path))
    root = Path(root_dir) if root_dir else benchmark_root()
    violation = _as_of_violation(task, root)
    workdir = Path(tempfile.mkdtemp(prefix=f"bench-{task['id']}-", dir=out_dir))
    if violation:
        return TaskRun(task["id"], task["kind"], "fail", 0.0, str(workdir), [], violation, 0.0, False)
    limit = min(int(task.get("time_limit_min", MAX_MINUTES)), MAX_MINUTES)
    seconds = float(limit_seconds) if limit_seconds is not None else float(limit * 60)
    started = time.monotonic()
    timed_out = False
    can_alarm = hasattr(signal, "SIGALRM") and threading.current_thread() is threading.main_thread()

    def _on_alarm(signum, frame):
        raise _TaskTimeout()

    previous = None
    if can_alarm:
        previous = signal.signal(signal.SIGALRM, _on_alarm)
        signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        outputs = list(executor(task, workdir))
        elapsed = time.monotonic() - started
        if elapsed > seconds:
            timed_out = True
        status = "pass" if not timed_out else "fail"
        error = "" if status == "pass" else f"exceeded the {seconds:.0f}s time limit"
    except _TaskTimeout:
        outputs = []
        elapsed = time.monotonic() - started
        timed_out = True
        status = "fail"
        error = f"exceeded the {seconds:.0f}s time limit"
    except Exception as exc:  # a task failure is recorded, not hidden
        outputs = []
        elapsed = time.monotonic() - started
        status = "blocked"
        error = f"{type(exc).__name__}: {exc}"
    finally:
        if can_alarm:
            signal.setitimer(signal.ITIMER_REAL, 0)
            if previous is not None:
                signal.signal(signal.SIGALRM, previous)
    cost = 0.0
    metrics_file = workdir / "metrics.json"
    if metrics_file.is_file():
        try:
            cost = float(json.loads(metrics_file.read_text(encoding="utf-8")).get("cost", 0.0))
        except (json.JSONDecodeError, TypeError, ValueError):
            cost = 0.0
    budget = float(task.get("cost_budget", 0.0))
    if status == "pass" and budget and cost > budget:
        status = "fail"
        error = f"cost {cost:.4f} exceeds budget {budget:.4f}"
    return TaskRun(task["id"], task["kind"], status, round(elapsed, 2), str(workdir), outputs, error, cost, True)


def run_suite(
    *,
    suite: str | Path,
    task: str | None = None,
    all_tasks: bool = False,
    out_dir: str | Path = "results",
    executor: Callable[[dict, Path], Iterable[str]] | None = None,
    resume: bool = True,
    score_outputs: bool = False,
) -> dict:
    """Run one task or the whole suite. Requires an executor (the agent harness).

    A completed task leaves `<task>.done.json`; a resumed batch skips it and never
    redoes completed work. The task's as-of cutoff and 90-minute limit are recorded
    with every run.
    """
    if executor is None:
        raise UsageError("benchmark run requires an executor; call run_suite(executor=...) from the harness")
    suite_path = Path(suite)
    if not suite_path.is_absolute():
        candidate = benchmark_root() / suite_path
        suite_path = candidate if candidate.is_file() else Path.cwd() / suite_path
    validation = validate_suite(suite_path)
    if not validation["ok"]:
        raise UsageError("suite invalid: " + "; ".join(validation["errors"]))
    document = load_document(suite_path)
    validate_document(document, "suite")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if task and not all_tasks:
        task_path = suite_path.parent / task
        run = run_task(task_path, executor=executor, out_dir=out)
        payload = run.__dict__
        if score_outputs and run.status == "pass":
            payload["scorecard"] = _score_run(task_path, run, out)
        return {"ok": run.status == "pass", "runs": [payload]}
    runs = []
    for task_ref in document["tasks"]:
        task_path = suite_path.parent / task_ref
        task_id = task_path.stem
        done_path = out / f"{task_id}.done.json"
        current_hash = task_hash(task_path)
        if resume and done_path.is_file():
            try:
                previous = json.loads(done_path.read_text(encoding="utf-8"))
                if previous.get("task_hash") == current_hash:
                    runs.append(previous)
                    continue
            except json.JSONDecodeError:
                pass
        run = run_task(task_path, executor=executor, out_dir=out)
        payload = run.__dict__
        payload["task_hash"] = current_hash
        payload["as_of_cutoff"] = load_document(task_path).get("as_of_cutoff")
        payload["time_limit_min"] = min(int(load_document(task_path).get("time_limit_min", MAX_MINUTES)), MAX_MINUTES)
        if score_outputs and run.status == "pass":
            payload["scorecard"] = _score_run(task_path, run, out)
        done_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        runs.append(payload)
    return {
        "ok": all(run["status"] == "pass" for run in runs),
        "runs": runs,
        "completed": sum(1 for run in runs if run["status"] == "pass"),
    }


def _score_run(task_path: Path, run: TaskRun, out: Path) -> str:
    from . import scoring

    task = load_document(task_path)
    outputs = [
        str(Path(run.workdir) / item) if not Path(item).is_absolute() else item
        for item in run.outputs
    ]
    review_file = Path(run.workdir) / "review.json"
    reviewers = None
    if review_file.is_file():
        try:
            payload = json.loads(review_file.read_text(encoding="utf-8"))
            reviewers = payload.get("reviewer_scores") if isinstance(payload, dict) else None
        except json.JSONDecodeError:
            reviewers = None
    result = scoring.score_task(
        task,
        outputs,
        out_dir=out,
        metrics_path=Path(run.workdir) / "metrics.json",
        reviewer_scores=reviewers,
    )
    return result["scorecard"]


def run_references(
    suite_path: str | Path,
    out_dir: str | Path,
    task_ids: Sequence[str] | None = None,
) -> dict:
    """Run every selected reference answer through the deterministic checks."""
    suite_file = Path(suite_path)
    if not suite_file.is_absolute():
        candidate = benchmark_root() / suite_file
        suite_file = candidate if candidate.is_file() else Path.cwd() / suite_file
    suite = load_document(suite_file)
    validate_document(suite, "suite")
    selected = set(task_ids or [])
    results = []
    for reference in suite["tasks"]:
        task_id = Path(reference).stem
        if selected and task_id not in selected:
            continue
        results.append(run_reference(suite_file, task_id, out_dir))
    failed = [result["task"] for result in results if not result.get("ok")]
    return {
        "ok": not failed,
        "tasks": len(results),
        "failed": failed,
        "runs": results,
        "summary": f"{len(results) - len(failed)}/{len(results)} references pass",
    }


WORKBOOK_FIXTURES: tuple[tuple[str, str], ...] = (
    ("dcf", "dcf.json"),
    ("lbo", "lbo.json"),
    ("sotp", "sotp.json"),
    ("comps", "comps.json"),
    ("spreading", "statement-export.json"),
    ("extraction", "statement-export.json"),
    ("scenario", "scenario-sensitivity.json"),
    ("three-statement", "3-statement.json"),
)

DECK_PLANS: tuple[tuple[str, str], ...] = (
    ("lightning", "pitch-lightning.json"),
    ("pitch", "pitch-10min.json"),
    ("earnings", "equity-research-core.json"),
    ("sector", "industry-peer.json"),
    ("industry", "industry-peer.json"),
    ("catalyst", "bio-pharm.json"),
    ("readout", "bio-pharm.json"),
    ("pipeline", "bio-pharm.json"),
    ("kpi", "business-intelligence.json"),
    ("operating", "business-intelligence.json"),
    ("comps", "industry-peer.json"),
)


def _workbook_fixture(task: Mapping) -> str:
    workflow = str(task.get("workflow_source", "")).lower()
    for token, fixture in WORKBOOK_FIXTURES:
        if token in workflow:
            return fixture
    return "3-statement.json"


def _deck_plan(task: Mapping) -> str:
    workflow = str(task.get("workflow_source", "")).lower()
    for token, plan in DECK_PLANS:
        if token in workflow:
            return plan
    return "pitch-12.json"


def run_reference(suite_path: str | Path, task_id: str, out_dir: str | Path) -> dict:
    """Run one reference answer through the deterministic checks.

    The reference is built by the kit itself from the fixture that matches the
    task's workflow and from the deck plan that matches its deliverable class,
    so a failing objective check means the check or the builder regressed —
    not the model.
    """
    from .. import manifest as mf, pptx_build, xlsx_audit, xlsx_build
    from ..benchmark import checks as ck
    from ..paths import kit_root

    suite_file = Path(suite_path)
    if not suite_file.is_absolute():
        candidate = benchmark_root() / suite_file
        suite_file = candidate if candidate.is_file() else Path.cwd() / suite_file
    suite = load_document(suite_file)
    task_file = next((suite_file.parent / ref for ref in suite["tasks"] if Path(ref).stem == task_id), None)
    if task_file is None or not task_file.is_file():
        raise UsageError(f"unknown benchmark task: {task_id}")
    task = load_document(task_file)
    kit = kit_root()
    out = Path(out_dir) / "reference"
    out.mkdir(parents=True, exist_ok=True)
    deliverables = set(task.get("deliverables") or [])
    both = "xlsx" in deliverables and "pptx" in deliverables
    checks: list[dict] = []
    artifacts: list[str] = []
    fixtures_used: list[str] = []

    if "xlsx" in deliverables:
        fixture = _workbook_fixture(task)
        workbook = out / f"{task_id}-reference.xlsx"
        if workbook.exists():
            workbook.unlink()
        result = xlsx_build.build_workbook(
            spec_path=kit / "tests" / "fixtures" / "office" / "workbooks" / fixture,
            out_path=workbook,
            overwrite=True,
        )
        manifest = mf.load_manifest(workbook)
        audit = xlsx_audit.audit_workbook(workbook)
        checks += ck.suffixed(
            ck.workbook_checklist(
                workbook,
                audit=audit,
                recalc=result["recalc"],
                manifest=manifest,
                native_chart=bool(task.get("native_chart")),
            ),
            both,
            "xlsx",
        )
        artifacts.append(str(workbook))
        fixtures_used.append(fixture)

    if "pptx" in deliverables:
        plan_name = _deck_plan(task)
        plan_path = kit / "tests" / "fixtures" / "office" / "slide-plans" / plan_name
        deck = out / f"{task_id}-reference.pptx"
        if deck.exists():
            deck.unlink()
        deck_result = pptx_build.build_deck(
            spec_path=plan_path,
            out_path=deck,
            model_path=kit / "tests" / "fixtures" / "office" / "workbooks" / "deck-model.xlsx",
            overwrite=True,
        )
        gates = deck_result["gates"]
        plan_doc = load_document(plan_path)
        deck_as_of = str(plan_doc.get("as_of_cutoff") or plan_doc.get("as_of_date") or "")
        cutoff = str(task.get("as_of_cutoff") or "")
        as_of_ok = not cutoff or not deck_as_of or deck_as_of <= cutoff
        checks += ck.suffixed(
            ck.deck_checklist(
                deck,
                gates=gates,
                as_of=as_of_ok,
                native_chart=bool(task.get("native_chart")),
                pitch=(task.get("kind") == "pitch_deck"),
            ),
            both,
            "pptx",
        )
        artifacts.append(str(deck))
        fixtures_used.append(plan_name)

    failed = [check["id"] for check in checks if check["status"] not in {"pass", "warn"}]
    warnings = [check["id"] for check in checks if check["status"] == "warn"]
    scorecard = {
        "task_id": task_id,
        "run_type": "reference_only",
        "deterministic_checks": checks,
        "reviewer_scores": [],
        "total": 100.0 if not failed else 0.0,
        "cost": 0.0,
        "time": 0.0,
        "status": "pass" if not failed else "fail",
        "caveats": [
            "Reference-only run: the kit built the deliverable from "
            + ", ".join(fixtures_used)
            + " to prove the objective checks are satisfiable; agent reasoning is scored separately.",
            f"Task template {task.get('template_id')} and the {task.get('time_limit_min')}-minute limit are declared for the agent run; "
            "the reference run builds with the house fixture template and does not produce the memo deliverable.",
        ]
        + ([] if not warnings else [f"advisory warnings: {', '.join(warnings)}"])
        + ([] if not failed else [f"failed: {', '.join(failed)}"]),
        "cache_hit_rate": 0.0,
        "turns": 0,
    }
    validate_document(scorecard, "reference scorecard")
    (out / f"{task_id}.scorecard.json").write_text(json.dumps(scorecard, indent=2) + "\n", encoding="utf-8")
    return {
        "ok": not failed,
        "task": task_id,
        "checks": checks,
        "artifacts": artifacts,
        "scorecard": str(out / f"{task_id}.scorecard.json"),
    }
