"""Spec 067 FR-012/SC-012 — every count carries number, population, n and date."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
FIXTURES = ROOT / "tests/fixtures/067/count"

from count_report import check_count, check_gate_result, format_count  # noqa: E402
import jsonschema  # noqa: E402


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_sentence_form_carries_all_four_fields():
    assert check_count(_fixture("positive/sentence.json")) == []


def test_atomic_record_form_carries_all_four_fields():
    assert check_count(_fixture("positive/record.json")) == []


def test_missing_n_is_named():
    problems = check_count(_fixture("negative/missing_n.json"))
    assert problems
    assert any("n" in problem for problem in problems)


def test_sentence_missing_population_is_rejected():
    payload = {
        "number": 3,
        "population": "skills",
        "n": 3,
        "measured_at": "2026-12-04",
        "sentence": "3 of 3 skills passed on 2026-12-04.",
    }
    payload["sentence"] = "3 of 3 passed on 2026-12-04."
    problems = check_count(payload)
    assert any("population" in problem for problem in problems)


def test_formatter_renders_one_sentence():
    sentence = format_count(
        number=3,
        population="skills",
        n=3,
        measured_at="2026-12-04",
    )
    assert "3" in sentence
    assert "skills" in sentence
    assert "2026-12-04" in sentence


def test_fixtures_validate_against_the_json_schema():
    schema = json.loads((
        ROOT.parent / "specs/067-agent-validation-layer/contracts/count-report.schema.json"
    ).read_text(encoding="utf-8"))
    for name in ("positive/sentence.json", "positive/record.json"):
        jsonschema.validate(_fixture(name), schema)


def test_gate_result_is_an_atomic_count_record():
    result = {
        "population": "one artifact",
        "n": 1,
        "measured_at": "2026-09-08",
    }
    assert check_gate_result(result) == []
    assert check_gate_result({"population": "one artifact", "measured_at": "2026-09-08"})
