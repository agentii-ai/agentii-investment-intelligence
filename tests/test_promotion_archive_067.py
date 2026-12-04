"""Spec 067 FR-023 — the archive is a real Parquet object."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

pytest.importorskip("pyarrow")
from promotion_archive import encode_parquet  # noqa: E402


def test_parquet_archive_has_one_row_per_promoted_figure(tmp_path):
    out = tmp_path / "run-1.parquet"
    count = encode_parquet([
        {"figure_id": "f1", "verdict": "VERIFIED", "payload": {"v": 1}},
        {"figure_id": "f2", "verdict": "VERIFIED", "payload": {"v": 2}},
    ], out)
    assert count == 2
    assert out.read_bytes()[:4] == b"PAR1"
    import pyarrow.parquet as pq
    table = pq.read_table(out)
    assert table.num_rows == 2
    assert table.column("figure_id").to_pylist() == ["f1", "f2"]
