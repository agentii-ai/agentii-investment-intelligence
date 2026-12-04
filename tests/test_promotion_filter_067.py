"""Spec 067 US5 — promotion is a filter at the figure level."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from promotion import FigureRecord, build_promotion_record  # noqa: E402


def test_refuted_and_unverified_figures_are_dropped():
    record = build_promotion_record(
        run_id="run-1",
        user_id="user-1",
        figures=[
            FigureRecord("f1", "VERIFIED", {"v": 1}),
            FigureRecord("f2", "REFUTED", {"v": 2}, reason="wrong number"),
            FigureRecord("f3", "UNVERIFIED", {"v": 3}, reason="one source"),
        ],
        object_expires_at="2028-12-03T00:00:00Z",
        promoted_at="2026-12-03T00:00:00Z",
    )
    assert record["passed_validation"] is True
    assert record["item_count"] == 1
    assert record["drop_count"] == 2
    assert "wrong number" in record["drop_reason"]
    assert record["object_pointer"].endswith("run-1.parquet")


def test_all_dropped_run_still_keeps_the_index_row():
    record = build_promotion_record(
        run_id="run-2",
        user_id="user-1",
        figures=[FigureRecord("f1", "REFUTED", {}, reason="bad")],
        object_expires_at="2028-12-03T00:00:00Z",
        promoted_at="2026-12-03T00:00:00Z",
    )
    assert record["passed_validation"] is False
    assert record["object_pointer"] is None
    assert record["item_count"] == 0
    assert record["drop_count"] == 1
