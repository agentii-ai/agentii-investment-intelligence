"""Spec 067 US4 — content-derived decision ids and append-only records."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT.parent / "agentii" / "models" / "src"))

from validation_gate import validate_edges, write_decision_record  # noqa: E402
from validation_ids import decision_id_for  # noqa: E402


def _node(recorded_at="2026-12-03T12:00:00Z", run_id="run-1", decision_id=None):
    node = {
        "run_id": run_id,
        "category": "figure",
        "scenario": "revenue",
        "reasoning": "took the page value",
        "outcome": "revenue=1.0B",
        "confidence": 0.5,
        "entities": ["NVDA"],
        "valid_at": "2026-09-08",
        "recorded_at": recorded_at,
        "period_ids": [],
        "evidence_ids": [],
    }
    node["decision_id"] = decision_id or decision_id_for(
        category=node["category"],
        scenario=node["scenario"],
        reasoning=node["reasoning"],
        outcome=node["outcome"],
        confidence=node["confidence"],
        valid_at=node["valid_at"],
        period_ids=node["period_ids"],
        evidence_ids=node["evidence_ids"],
    )
    return node


def test_writer_appends_decision_and_edges(tmp_path):
    path = tmp_path / "decisions.ndjson"
    write_decision_record(path, _node(), [
        {"source": "a", "target": "b", "edge_type": "CAUSED",
         "valid_from": "2026-09-08", "valid_to": None, "recorded_at": "2026-12-03T12:00:00Z"}
    ])
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows[0]["type"] == "decision"
    assert rows[1]["type"] == "edge"


def test_unlisted_edge_is_rejected():
    assert validate_edges([{"edge_type": "MAYBE"}])
    with pytest.raises(ValueError):
        write_decision_record(Path("/tmp/never.ndjson"), _node(),
                              [{"edge_type": "MAYBE"}])


def test_writer_rejects_a_supplied_id_that_does_not_match_the_canonical_fields():
    node = _node()
    node["outcome"] = "revenue=2.0B"
    with pytest.raises(ValueError):
        write_decision_record(Path("/tmp/never.ndjson"), node)


def test_writer_marks_a_decision_without_a_cause(tmp_path):
    path = tmp_path / "decisions.ndjson"
    write_decision_record(path, _node())
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows[0]["type"] == "decision"
    assert any(row.get("type") == "cause_not_recorded" for row in rows)


def test_writer_ids_match_across_independent_runs(tmp_path):
    a = tmp_path / "a.ndjson"
    b = tmp_path / "b.ndjson"
    write_decision_record(a, _node(run_id="run-1"))
    write_decision_record(b, _node(run_id="run-2", recorded_at="2026-12-04T12:00:00Z"))
    id_a = json.loads(a.read_text().splitlines()[0])["decision_id"]
    id_b = json.loads(b.read_text().splitlines()[0])["decision_id"]
    assert id_a == id_b


def test_writer_emits_prov_o_when_requested(tmp_path):
    path = tmp_path / "decisions.ndjson"
    prov = tmp_path / "decisions.prov.json"
    node = _node()
    write_decision_record(
        path,
        node,
        [{"source": node["decision_id"], "target": "cause-1", "edge_type": "CAUSED",
          "valid_from": "2026-09-08", "valid_to": None,
          "recorded_at": "2026-12-03T12:00:00Z"}],
        prov_path=prov,
    )
    graph = json.loads(prov.read_text())
    assert graph["term_table_version"] == "1.0.0"
    assert any(item.get("@id") == node["decision_id"] for item in graph["@graph"])


def test_decision_id_is_stable_across_run_and_recorded_at():
    from agentii_models.validation import decision_id_for as model_decision_id_for

    kwargs = dict(category="figure", scenario="revenue", reasoning="r",
                  outcome="o", confidence=0.5, valid_at="2026-09-08")
    a = model_decision_id_for(**kwargs)
    b = model_decision_id_for(**kwargs)
    assert a == b
    assert a.startswith("dec_") and len(a) == 30
    assert decision_id_for(**kwargs) == a
