"""Benchmark suite, reference run and cost/cache report (FR-140–FR-147)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from office.benchmark import report, rubric, runner, score

pytestmark = [pytest.mark.office, pytest.mark.benchmark]

KIT = Path(__file__).resolve().parents[1]
ROOT = KIT / "benchmarks" / "073"
SUITE = ROOT / "suite.json"


def _tasks() -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted((ROOT / "tasks").glob("*/*.json"))]


def test_suite_validates_and_counts():
    result = runner.validate_suite(SUITE)
    assert result["ok"] is True, result["errors"]
    assert result["tasks"] == 131
    tasks = _tasks()
    assert sum(1 for task in tasks if task["kind"] == "pe_workflow") == 58
    assert sum(1 for task in tasks if task["kind"] == "ic_deck") == 61
    assert sum(1 for task in tasks if task["kind"] == "pitch_deck") == 12
    assert sum(1 for task in tasks if task.get("native_chart")) >= 36


def test_every_task_is_workflow_derived_and_bounded():
    for task in _tasks():
        assert task["workflow_source"]
        assert task["messy_element"]
        assert task["as_of_cutoff"] == "2026-06-30"
        assert task["time_limit_min"] <= 90
        assert task["cost_budget"] > 0
        assert task["rubric"]["dimensions"]
        assert task["reference_answer"].startswith("answers/")


def test_data_rooms_are_licensed_and_100_documents_each():
    for room in range(1, 6):
        directory = ROOT / "data-rooms" / f"data-room-{room}"
        docs = [path for path in directory.glob("*.md")]
        assert len(docs) >= 100, directory
        index = json.loads((directory / "index.json").read_text(encoding="utf-8"))
        assert index["documents"] >= 100
        assert "licence" in index and "provenance" in index
        assert index["as_of_cutoff"] == "2026-06-30"


def test_data_room_documents_state_their_as_of_date():
    for room in range(1, 6):
        directory = ROOT / "data-rooms" / f"data-room-{room}"
        for path in directory.glob("*.md"):
            match = runner.AS_OF_LINE.search(path.read_text(encoding="utf-8"))
            assert match, path
            assert match.group(1) <= "2026-06-30", path


def test_as_of_enforcement_scans_data_room_documents(tmp_path):
    root = tmp_path / "bench"
    room = root / "data-rooms" / "data-room-9"
    room.mkdir(parents=True)
    (room / "index.json").write_text(json.dumps({"as_of_cutoff": "2026-06-30"}), encoding="utf-8")
    task = {"as_of_cutoff": "2026-06-30", "data_room": "data-room-9", "fixtures": []}
    (room / "doc.md").write_text("# Doc\n\nAs of: 2026-05-01\n\nMetric,Value\n", encoding="utf-8")
    assert runner._as_of_violation(task, root) == ""
    (room / "doc.md").write_text("# Doc\n\nAs of: 2026-07-01\n\nMetric,Value\n", encoding="utf-8")
    assert "2026-07-01" in runner._as_of_violation(task, root)


def test_data_rooms_have_a_top_level_provenance_index():
    index = json.loads((ROOT / "data-rooms" / "index.json").read_text(encoding="utf-8"))
    assert index["rooms"] and len(index["rooms"]) == 5
    assert index["licence"]
    assert index["provenance"]
    assert index["as_of_cutoff"] == "2026-06-30"
    assert all(room["documents"] >= 100 for room in index["rooms"])


def test_two_firm_templates_with_profiles():
    registry = json.loads((ROOT / "templates" / "registry.json").read_text(encoding="utf-8"))
    assert len(registry["templates"]) == 2
    for entry in registry["templates"]:
        assert entry["profile"]["layouts"]
        assert entry["tokens_version"] == "1.2.0"
        assert (ROOT / "templates" / entry["path"]).is_file()


def test_rubric_is_valid():
    document = json.loads((ROOT / "rubrics" / "rubric-v1.json").read_text(encoding="utf-8"))
    rubric.validate_rubric(document)
    assert {dimension["name"] for dimension in document["dimensions"]} >= {
        "substance",
        "model_ties",
        "language",
        "layout",
        "template_compliance",
        "deterministic_checks",
    }


def test_reference_answers_are_substantive_and_task_specific():
    tasks = _tasks()
    texts = {}
    for task in tasks:
        text = (ROOT / task["reference_answer"]).read_text(encoding="utf-8")
        assert "Tied to the model and the data room." not in text
        assert len(text) >= 1200, task["id"]
        assert task["title"] in text, task["id"]
        assert task["workflow_source"] in text, task["id"]
        assert task["messy_element"][:40] in text, task["id"]
        texts[task["id"]] = text
    assert len(set(texts.values())) == len(tasks)


def test_reference_selection_is_task_aware():
    tasks = {task["id"]: task for task in _tasks()}
    by_workflow = {}
    for task in tasks.values():
        by_workflow.setdefault(task["workflow_source"], task)
    assert runner._workbook_fixture(by_workflow["three-statement model"]) == "3-statement.json"
    assert runner._workbook_fixture(by_workflow["DCF valuation"]) == "dcf.json"
    assert runner._workbook_fixture(by_workflow["LBO returns"]) == "lbo.json"
    assert runner._workbook_fixture(by_workflow["trading comps"]) == "comps.json"
    assert runner._workbook_fixture(by_workflow["data-room extraction and spreading financials"]) == "statement-export.json"
    assert runner._deck_plan(by_workflow["lender presentation"]) == "pitch-12.json"
    assert runner._deck_plan(by_workflow["comps refresh"]) == "industry-peer.json"


def test_reference_run_is_task_aware(tmp_path):
    pe = runner.run_reference(SUITE, "pe-001", tmp_path / "pe")
    assert pe["ok"] is True, pe["checks"]
    assert any(path.endswith(".xlsx") for path in pe["artifacts"])
    pe_ids = {check["id"] for check in pe["checks"]}
    assert {"zero-formula-errors", "checks-tie", "as-of-respected"} <= pe_ids

    ic = runner.run_reference(SUITE, "ic-001", tmp_path / "ic")
    assert ic["ok"] is True, ic["checks"]
    assert any(path.endswith(".pptx") for path in ic["artifacts"])
    ic_ids = {check["id"] for check in ic["checks"]}
    assert {"design-conformance", "number-consistency", "traceability", "native-charts"} <= ic_ids
    assert "zero-formula-errors" not in ic_ids
    card = json.loads(Path(ic["scorecard"]).read_text(encoding="utf-8"))
    assert card["total"] == 100.0


def test_reference_answer_passes_every_objective_check(tmp_path):
    result = runner.run_reference(SUITE, "pe-001", tmp_path / "results")
    assert result["ok"] is True, result["checks"]
    assert all(check["status"] == "pass" for check in result["checks"])
    card = json.loads(Path(result["scorecard"]).read_text(encoding="utf-8"))
    assert card["total"] == 100.0
    assert card["status"] == "pass"


def test_run_all_references_accepts_a_task_subset(tmp_path):
    result = runner.run_references(SUITE, tmp_path, task_ids=["pe-001", "ic-001"])
    assert result["ok"] is True, result["failed"]
    assert result["tasks"] == 2
    assert result["summary"] == "2/2 references pass"


def test_score_finds_scorecards_in_the_reference_subdirectory(tmp_path):
    nested = tmp_path / "reference"
    nested.mkdir()
    (nested / "pe-001.scorecard.json").write_text(
        json.dumps({"task_id": "pe-001", "kind": "pe_workflow", "total": 100.0, "status": "pass"}),
        encoding="utf-8",
    )
    cards = score.load_scorecards(tmp_path)
    assert len(cards) == 1
    assert cards[0]["task_id"] == "pe-001"


def test_gate_b_record(tmp_path):
    reference = runner.run_reference(SUITE, "pe-001", tmp_path / "results")
    tasks = _tasks()
    record = {
        "gate": "B",
        "suite_valid": runner.validate_suite(SUITE)["ok"],
        "tasks": len(tasks),
        "pe": sum(1 for task in tasks if task["kind"] == "pe_workflow"),
        "ic": sum(1 for task in tasks if task["kind"] == "ic_deck"),
        "pitch": sum(1 for task in tasks if task["kind"] == "pitch_deck"),
        "native_chart_tasks": sum(1 for task in tasks if task.get("native_chart")),
        "data_rooms": 5,
        "data_room_documents": sum(len(list((ROOT / "data-rooms" / f"data-room-{room}").glob("*.md"))) for room in range(1, 6)),
        "templates": 2,
        "reference_checks": len(reference["checks"]),
        "reference_all_pass": reference["ok"],
        "cost_regression_status": "no_baseline",
        "caveats": ["Only the reference task was executed; the full agent run is recorded separately."],
    }
    out = tmp_path / "results" / "gate-b.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    assert record["reference_all_pass"] is True
    assert record["caveats"]


def test_resume_does_not_redo_completed_tasks(tmp_path):
    calls = {"count": 0}

    def executor(task, workdir):
        calls["count"] += 1
        return []

    first = runner.run_suite(suite=SUITE, all_tasks=True, out_dir=tmp_path / "results", executor=executor)
    assert first["ok"] is True
    assert first["completed"] == 131
    assert calls["count"] == 131
    second = runner.run_suite(suite=SUITE, all_tasks=True, out_dir=tmp_path / "results", executor=executor)
    assert second["ok"] is True
    assert calls["count"] == 131  # nothing redone


def test_two_reviewer_calibration():
    a = [{"dimension": "substance", "score": 3}, {"dimension": "layout", "score": 4}]
    b = [{"dimension": "substance", "score": 3}, {"dimension": "layout", "score": 2}]
    result = rubric.calibrate(a, b, tolerance=1)
    assert result["ok"] is False
    assert result["disagreements"][0]["dimension"] == "layout"


def test_aggregate_and_report_no_baseline(tmp_path):
    cards = [
        {"task_id": "pe-001", "kind": "pe_workflow", "total": 90, "cost": 0.2, "time": 10, "cache_hit_rate": 0.5, "turns": 3, "status": "pass", "caveats": []},
        {"task_id": "ic-001", "kind": "ic_deck", "total": 80, "cost": 0.4, "time": 20, "cache_hit_rate": 0.3, "turns": 4, "status": "pass", "caveats": ["reviewer disagreement"]},
    ]
    aggregate = score.aggregate(cards)
    assert aggregate["score"] == 85.0
    assert aggregate["cost_regression_status"] == "no_baseline"
    text = report.render_report(aggregate, cards)
    assert "cache hit rate" in text.lower()
    assert "reviewer disagreement" in text


def test_aggregate_collapses_reference_caveats():
    cards = [
        {"task_id": "pe-001", "total": 100, "status": "pass", "caveats": ["Reference-only run: a"]},
        {"task_id": "ic-001", "total": 100, "status": "pass", "caveats": ["Reference-only run: b"]},
    ]
    aggregate = score.aggregate(cards)
    collapsed = [caveat for caveat in aggregate["caveats"] if caveat.startswith("Reference-only run for 2")]
    assert len(collapsed) == 1
    assert "agent reasoning is scored separately" in collapsed[0]


def test_aggregate_cost_regression():
    cards = [{"task_id": "pe-001", "kind": "pe_workflow", "total": 90, "cost": 1.0, "time": 1, "cache_hit_rate": 0.5, "turns": 1, "status": "pass", "caveats": []}]
    aggregate = score.aggregate(cards, baseline_cost=0.5, threshold=0.10)
    assert aggregate["cost_regression_status"] == "fail"


def test_category_scores_use_pe_and_ic(tmp_path):
    cards = [
        {"task_id": "pe-001", "total": 90, "cost": 0.1, "time": 1, "cache_hit_rate": 0.5, "turns": 1, "status": "pass", "caveats": []},
        {"task_id": "ic-001", "total": 70, "cost": 0.1, "time": 1, "cache_hit_rate": 0.5, "turns": 1, "status": "pass", "caveats": []},
    ]
    aggregate = score.aggregate(cards)
    assert aggregate["category_scores"] == {"pe": 90.0, "ic": 70.0}


def test_report_includes_time_column():
    aggregate = score.aggregate([{"task_id": "pe-001", "total": 90, "cost": 0.1, "time": 12, "cache_hit_rate": 0.5, "turns": 1, "status": "pass", "caveats": []}])
    text = report.render_report(aggregate, [{"task_id": "pe-001", "total": 90, "cost": 0.1, "time": 12, "turns": 1, "status": "pass"}])
    assert "Time" in text and "12" in text


def test_run_task_enforces_a_hard_time_limit(tmp_path):
    import time

    task = {
        "id": "pe-999", "kind": "pe_workflow", "title": "timeout probe",
        "workflow_source": "test", "messy_element": "test",
        "inputs": ["a", "b"], "deliverables": ["xlsx"],
        "reference_answer": "answers/pe-999.md",
        "rubric": {"version": "1.0.0", "dimensions": [{"name": "substance", "levels": ["0", "1"]}]},
        "scoring_dimensions": ["substance"], "time_limit_min": 1,
        "cost_budget": 1.0, "data_room": "data-room-1", "template_id": "firm-a",
        "fixtures": ["a"], "as_of_cutoff": "2026-06-30",
    }
    task_path = tmp_path / "pe-999.json"
    task_path.write_text(json.dumps(task), encoding="utf-8")

    def slow(task, workdir):
        time.sleep(3)
        return []

    started = time.monotonic()
    run = runner.run_task(task_path, executor=slow, out_dir=tmp_path, limit_seconds=1)
    assert run.status == "fail"
    assert "time" in run.error.lower()
    assert time.monotonic() - started < 2.5


def test_run_task_enforces_as_of_and_cost_budget(tmp_path):
    task = {
        "id": "pe-998", "kind": "pe_workflow", "title": "limits probe",
        "workflow_source": "test", "messy_element": "test",
        "inputs": ["a", "b"], "deliverables": ["xlsx"],
        "reference_answer": "answers/pe-998.md",
        "rubric": {"version": "1.0.0", "dimensions": [{"name": "substance", "levels": ["0", "1"]}]},
        "scoring_dimensions": ["substance"], "time_limit_min": 1,
        "cost_budget": 0.5, "data_room": "data-room-1", "template_id": "firm-a",
        "fixtures": ["a"], "as_of_cutoff": "2025-01-01",
    }
    task_path = tmp_path / "pe-998.json"
    task_path.write_text(json.dumps(task), encoding="utf-8")
    room = tmp_path / "data-room-1"
    room.mkdir()
    (room / "index.json").write_text(json.dumps({"as_of_cutoff": "2026-06-30"}), encoding="utf-8")

    def expensive(task, workdir):
        (workdir / "metrics.json").write_text(json.dumps({"cost": 2.0}), encoding="utf-8")
        return []

    run = runner.run_task(task_path, executor=expensive, out_dir=tmp_path, root_dir=tmp_path)
    assert run.status == "fail"
    assert "as-of" in run.error or "cost" in run.error


def test_benchmark_cli_can_run_the_reference(tmp_path):
    import subprocess
    import sys

    cli = KIT / "scripts" / "office_cli.py"
    result = subprocess.run(
        [sys.executable, str(cli), "benchmark", "run", "--suite", str(SUITE), "--task", "pe-001",
         "--reference", "--out", str(tmp_path / "results"), "--json"],
        cwd=str(KIT), capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True


def test_resume_reruns_a_changed_task(tmp_path):
    calls = {"count": 0}

    def executor(task, workdir):
        calls["count"] += 1
        return []

    out = tmp_path / "results"
    runner.run_suite(suite=SUITE, all_tasks=True, out_dir=out, executor=executor)
    assert calls["count"] == 131
    # Corrupt one done record's task hash: the task must re-run, the rest stay cached.
    done = out / "pe-001.done.json"
    payload = json.loads(done.read_text(encoding="utf-8"))
    payload["task_hash"] = "sha256:" + "0" * 64
    done.write_text(json.dumps(payload), encoding="utf-8")
    runner.run_suite(suite=SUITE, all_tasks=True, out_dir=out, executor=executor)
    assert calls["count"] == 132
