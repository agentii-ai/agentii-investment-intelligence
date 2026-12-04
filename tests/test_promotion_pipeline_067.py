"""Spec 067 FR-022/FR-023 — orchestration: local batch -> Parquet -> upload -> index -> ack."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

pytest.importorskip("pyarrow")
from promotion import (  # noqa: E402
    FigureRecord,
    append_promotion_batch,
    build_promotion_record,
    read_promotion_batch,
)
from promotion_archive import encode_parquet  # noqa: E402
from promotion_pipeline import promote_batch  # noqa: E402


def _record(run_id: str = "run-1", *, passed: bool = True) -> dict:
    figures = [FigureRecord("f1", "VERIFIED", {"v": 1})] if passed else [
        FigureRecord("f1", "REFUTED", {}, reason="bad")
    ]
    return build_promotion_record(
        run_id=run_id,
        user_id="user-1",
        figures=figures,
        object_expires_at="2028-12-03T00:00:00Z",
        promoted_at="2026-12-04T00:00:00Z",
    )


def test_pipeline_publishes_parquet_then_index_then_acknowledges(tmp_path):
    shard = tmp_path / "promotion.ndjson"
    append_promotion_batch(shard, [_record("run-1")])
    uploads: list[tuple[str, bytes]] = []
    inserted: list[dict] = []

    def upload(pointer: str, path: Path) -> None:
        uploads.append((pointer, path.read_bytes()))

    def insert(record: dict) -> None:
        inserted.append(record)

    count = promote_batch(
        shard,
        {"run-1": [{"figure_id": "f1", "verdict": "VERIFIED", "payload": {"v": 1}}]},
        upload=upload,
        insert=insert,
        encode=encode_parquet,
        workdir=tmp_path,
    )
    assert count == 1
    assert uploads and uploads[0][1][:4] == b"PAR1"
    assert inserted[0]["run_id"] == "run-1"
    assert read_promotion_batch(shard) == []


def test_pipeline_leaves_the_shard_when_upload_fails(tmp_path):
    shard = tmp_path / "promotion.ndjson"
    append_promotion_batch(shard, [_record("run-1")])

    def upload(pointer: str, path: Path) -> None:
        raise RuntimeError("r2 unavailable")

    with pytest.raises(RuntimeError):
        promote_batch(
            shard,
            {"run-1": []},
            upload=upload,
            insert=lambda record: None,
            encode=encode_parquet,
            workdir=tmp_path,
        )
    assert len(read_promotion_batch(shard)) == 1
