"""Cost, cache, turn accounting and the explicit no_baseline state (FR-146)."""
from __future__ import annotations

import json

import pytest

from office import metrics

pytestmark = pytest.mark.office


def test_turn_accounting_and_cost():
    record = metrics.Metrics(artifact="model.xlsx", model="default")
    record.record_turn(input_tokens=1000, output_tokens=500, cache_read_tokens=4000, cache_write_tokens=1000)
    record.record_turn(input_tokens=1000, output_tokens=500)
    snapshot = record.snapshot()
    assert snapshot["turns"] == 2
    assert snapshot["tokens"]["cache_read_tokens"] == 4000
    assert snapshot["cache_hit_rate"] == pytest.approx(4000 / 7000, abs=1e-4)
    assert snapshot["cost_usd"] > 0
    assert snapshot["regression"]["status"] == "no_baseline"


def test_no_baseline_is_explicit():
    record = metrics.Metrics(artifact="deck.pptx")
    record.record_turn(input_tokens=10, output_tokens=10)
    assert record.regression() == {"status": "no_baseline", "reasons": []}


def test_cost_regression_against_baseline():
    record = metrics.Metrics(artifact="model.xlsx", baseline=0.01)
    record.record_turn(input_tokens=100_000, output_tokens=10_000)
    result = record.regression()
    assert result["status"] == "regressed"
    assert result["reasons"]


def test_cache_floor_regression():
    record = metrics.Metrics(artifact="model.xlsx", baseline_cache_hit_rate=0.8)
    record.record_turn(input_tokens=1000, cache_read_tokens=100)
    result = record.regression()
    assert result["status"] == "regressed"
    assert any("cache" in reason for reason in result["reasons"])


def test_write_and_reload(tmp_path):
    record = metrics.Metrics(artifact="model.xlsx")
    record.record_turn(input_tokens=100, output_tokens=50)
    artifact = tmp_path / "model.xlsx"
    artifact.write_bytes(b"x")
    path = metrics.write_metrics(artifact, record)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["artifact"] == "model.xlsx"
    assert metrics.load_metrics(artifact)["turns"] == 1


def test_aggregate():
    rows = [
        {"cost_usd": 0.1, "turns": 2, "cache_hit_rate": 0.5},
        {"cost_usd": 0.2, "turns": 3, "cache_hit_rate": 0.7},
    ]
    result = metrics.aggregate(rows)
    assert result == {"artifacts": 2, "cost_usd": 0.3, "turns": 5, "cache_hit_rate": 0.6}
