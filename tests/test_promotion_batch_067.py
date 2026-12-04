"""Spec 067 FR-022/FR-023 — local NDJSON is the promotion write path."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from promotion import (  # noqa: E402
    acknowledge_promotion,
    append_promotion_batch,
    read_promotion_batch,
)


def test_batch_is_one_append_per_run_and_survives_a_read(tmp_path):
    shard = tmp_path / "promotion.ndjson"
    records = [{"run_id": "run-1", "item_count": 1}, {"run_id": "run-2", "item_count": 2}]
    assert append_promotion_batch(shard, records) == 2
    assert read_promotion_batch(shard) == records


def test_acknowledgement_deletes_only_acknowledged_runs(tmp_path):
    shard = tmp_path / "promotion.ndjson"
    append_promotion_batch(shard, [
        {"run_id": "run-1", "item_count": 1},
        {"run_id": "run-2", "item_count": 2},
    ])
    assert acknowledge_promotion(shard, {"run-1"}) == 1
    assert [row["run_id"] for row in read_promotion_batch(shard)] == ["run-2"]
