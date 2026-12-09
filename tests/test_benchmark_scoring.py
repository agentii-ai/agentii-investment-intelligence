"""Agent benchmark runs produce checks, metrics and scorecards (T197)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from office import pptx_build, xlsx_build
from office.benchmark import checks as ck, evidence, report, runner, score, scoring

pytestmark = [pytest.mark.office, pytest.mark.benchmark]

KIT = Path(__file__).resolve().parents[1]
SUITE = KIT / "benchmarks" / "073" / "suite.json"
WORKBOOK = KIT / "tests" / "fixtures" / "office" / "workbooks" / "3-statement.json"
PLAN = KIT / "tests" / "fixtures" / "office" / "slide-plans" / "pitch-12.json"
MODEL = KIT / "tests" / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"


def _task() -> dict:
    return {
        "id": "pe-900",
        "deliverables": ["xlsx", "memo_md"],
        "native_chart": False,
        "rubric": {
            "version": "1.0.0",
            "dimensions": [
                {"name": name, "levels": ["0", "1", "2", "3", "4"]}
                for name in ("substance", "model_ties", "language", "layout", "template_compliance", "deterministic_checks")
            ],
        },
    }


def test_score_task_reads_metrics_and_reviewer_scores(tmp_path):
    workbook = Path(
        xlsx_build.build_workbook(spec_path=WORKBOOK, out_path=tmp_path / "model.xlsx")["artifact"]
    )
    (tmp_path / "metrics.json").write_text(
        json.dumps({"cost": 0.42, "cache_hit_rate": 0.5, "turns": 3, "time": 12.5}),
        encoding="utf-8",
    )
    reviewers = [
        {"dimension": name, "score": 2, "max": 4}
        for name in ("substance", "model_ties", "language", "layout", "template_compliance", "deterministic_checks")
    ]
    result = scoring.score_task(_task(), [workbook], out_dir=tmp_path, reviewer_scores=reviewers)
    assert result["ok"] is True
    card = json.loads(Path(result["scorecard"]).read_text(encoding="utf-8"))
    assert card["status"] == "pass"
    assert card["total"] == 75.0
    assert card["cost"] == 0.42
    assert card["cache_hit_rate"] == 0.5
    assert card["turns"] == 3
    assert len(card["reviewer_scores"]) == 6


def test_run_suite_scores_a_real_executor_output(tmp_path):
    def executor(task, workdir):
        out = workdir / "model.xlsx"
        xlsx_build.build_workbook(spec_path=WORKBOOK, out_path=out)
        (workdir / "metrics.json").write_text(
            json.dumps({"cost": 0.1, "cache_hit_rate": 0.25, "turns": 2}), encoding="utf-8"
        )
        return ["model.xlsx"]

    result = runner.run_suite(
        suite=SUITE,
        task="tasks/pe/pe-001.json",
        out_dir=tmp_path / "results",
        executor=executor,
        score_outputs=True,
    )
    assert result["ok"] is True, result["runs"]
    scorecard = Path(result["runs"][0]["scorecard"])
    assert scorecard.is_file()
    card = json.loads(scorecard.read_text(encoding="utf-8"))
    assert card["task_id"] == "pe-001"
    assert card["status"] == "pass"
    assert card["cost"] == 0.1
    assert card["run_type"] == "agent"


def test_reference_run_is_labelled_and_shares_the_check_registry(tmp_path):
    result = runner.run_reference(SUITE, "pe-001", tmp_path / "results")
    card = json.loads(Path(result["scorecard"]).read_text(encoding="utf-8"))
    assert card["run_type"] == "reference_only"

    workbook = Path(result["artifacts"][0])
    shared = {check.id for check in ck.workbook_checklist(workbook)}
    scored = {check.id for check in scoring._workbook_checks(workbook, False)}
    assert shared == scored
    assert not hasattr(ck, "CHECKS")
    assert not hasattr(ck, "grade_reference_answer")


def test_score_results_derives_run_type_coverage_and_sc024(tmp_path):
    results = tmp_path / "results"
    results.mkdir()
    for index, run_type in enumerate(("reference_only", "reference_only"), start=1):
        card = {
            "task_id": f"pe-90{index}",
            "run_type": run_type,
            "deterministic_checks": [],
            "reviewer_scores": [],
            "total": 100.0,
            "cost": 0.0,
            "time": 0.0,
            "status": "pass",
            "caveats": [],
            "cache_hit_rate": 0.0,
            "turns": 0,
        }
        (results / f"pe-90{index}.scorecard.json").write_text(json.dumps(card), encoding="utf-8")

    out = tmp_path / "scorecard.json"
    outcome = score.score_results(results, out, suite=SUITE)
    aggregate = outcome["aggregate"]
    assert aggregate["run_type"] == "reference_only"
    assert aggregate["coverage"] == {"tasks_scored": 2, "suite_tasks": 131, "percent": 1.5}
    assert aggregate["sc024"] == "not_run"
    assert any("SC-024 is not_run" in caveat for caveat in aggregate["caveats"])

    rendered = report.render_report(aggregate, [])
    assert "- Run type: reference_only" in rendered
    assert "- Coverage: 2 / 131 tasks (1.5%)" in rendered
    assert "- SC-024: not_run" in rendered


def test_deck_scoring_renders_before_it_scores(tmp_path):
    deck = pptx_build.build_deck(
        spec_path=PLAN, out_path=tmp_path / "deck.pptx", model_path=MODEL
    )
    task = {
        **_task(),
        "id": "ic-900",
        "deliverables": ["pptx"],
    }
    result = scoring.score_task(task, [deck["artifact"]], out_dir=tmp_path / "scored")
    card = json.loads(Path(result["scorecard"]).read_text(encoding="utf-8"))
    visual = next(check for check in card["deterministic_checks"] if check["id"] == "visual-render")
    assert visual["status"] == "pass"
    assert (tmp_path / "scored" / "ic-900-deck-render").is_dir()


def test_evidence_regenerates_gate_b_and_reference_set(tmp_path):
    results = tmp_path / "results"
    reference = results / "reference"
    reference.mkdir(parents=True)
    card = {
        "task_id": "pe-001",
        "run_type": "reference_only",
        "deterministic_checks": [{"id": "opens-without-repair", "status": "pass"}],
        "reviewer_scores": [],
        "total": 100.0,
        "cost": 0.0,
        "time": 0.0,
        "status": "pass",
        "caveats": [],
        "cache_hit_rate": 0.0,
        "turns": 0,
    }
    (reference / "pe-001.scorecard.json").write_text(json.dumps(card), encoding="utf-8")

    outcome = evidence.build(SUITE, results)
    gate_b = json.loads((results / "gate-b.json").read_text(encoding="utf-8"))
    reference_set = json.loads((results / "reference-set.json").read_text(encoding="utf-8"))
    assert outcome["tasks"] == 131
    assert gate_b["reference_tasks"] == 1
    assert gate_b["coverage"] == "1/131"
    assert gate_b["run_type"] == "reference_only"
    assert gate_b["sc024"] == "not_run"
    assert reference_set["task_ids"] == ["pe-001"]
    assert (results / "report.md").is_file()


def test_a_partial_agent_run_does_not_claim_sc024(tmp_path):
    aggregate = score.aggregate(
        [
            {
                "task_id": "pe-001",
                "run_type": "agent",
                "total": 80.0,
                "status": "pass",
                "caveats": [],
            }
        ],
        suite_tasks=131,
    )
    assert aggregate["run_type"] == "agent"
    assert aggregate["sc024"] == "not_run"
    assert any("full declared suite" in caveat for caveat in aggregate["caveats"])
