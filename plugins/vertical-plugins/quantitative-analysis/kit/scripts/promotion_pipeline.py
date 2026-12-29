#!/usr/bin/env python3
"""Spec 067 FR-022/FR-023 — promotion orchestration.

Local NDJSON is the write path. One batch at a time: encode the promoted items as
Parquet, upload the object, insert the run-level index row, then acknowledge (and
only then delete) the local records. The storage clients are injectable so tests
never touch Neon or R2.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any, Callable, Mapping

from promotion import acknowledge_promotion, read_promotion_batch
from promotion_archive import encode_parquet

Upload = Callable[[str, Path], None]
Insert = Callable[[dict[str, Any]], None]
Encode = Callable[[list[dict[str, Any]], Path], int]


def promote_batch(
    shard_path: Path,
    items_by_run: Mapping[str, list[dict[str, Any]]],
    *,
    upload: Upload,
    insert: Insert,
    encode: Encode = encode_parquet,
    workdir: Path,
) -> int:
    """Publish every record, then acknowledge the batch.

    The local shard is only acknowledged after both the object and index writes
    succeed for every record. A failure leaves the shard intact for retry.
    """
    records = read_promotion_batch(shard_path)
    workdir.mkdir(parents=True, exist_ok=True)
    acknowledged: set[str] = set()
    for record in records:
        run_id = str(record.get("run_id") or "")
        if not run_id:
            continue
        items = list(items_by_run.get(run_id) or [])
        if record.get("passed_validation") and record.get("object_pointer"):
            parquet_path = workdir / f"{run_id}.parquet"
            encode(items, parquet_path)
            upload(str(record["object_pointer"]), parquet_path)
        insert(record)
        acknowledged.add(run_id)
    if acknowledged:
        acknowledge_promotion(shard_path, acknowledged)
    return len(acknowledged)


class R2Uploader:
    """Upload a local Parquet file to R2 using the existing boto3 dependency."""

    def __init__(
        self,
        *,
        bucket: str | None = None,
        endpoint_url: str | None = None,
        client: Any | None = None,
    ) -> None:
        self.bucket = bucket or os.environ.get("R2_BUCKET", "agentii-edgar-xbrl")
        if client is None:
            import boto3

            account = os.environ["R2_ACCOUNT_ID"]
            client = boto3.client(
                "s3",
                endpoint_url=endpoint_url
                or f"https://{account}.r2.cloudflarestorage.com",
                aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
            )
        self.client = client

    def __call__(self, pointer: str, path: Path) -> None:
        key = pointer.removeprefix("r2://")
        self.client.upload_file(
            str(path),
            self.bucket,
            key,
            ExtraArgs={"ContentType": "application/vnd.apache.parquet"},
        )


class NeonInserter:
    """Insert the run-level index row with the same ON CONFLICT rule as the TS query."""

    SQL = """
        INSERT INTO validation.promotion
          (run_id, user_id, promoted_at, passed_validation, drop_reason, drop_count,
           object_pointer, object_expires_at, payload_state, conclusion_digest, item_count)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (run_id) DO NOTHING
    """

    def __init__(self, dsn: str | None = None, connection: Any | None = None) -> None:
        if connection is None:
            import psycopg

            connection = psycopg.connect(dsn or os.environ["DATABASE_URL"])
        self.connection = connection

    def __call__(self, record: dict[str, Any]) -> None:
        self.connection.execute(self.SQL, (
            record["run_id"], record.get("user_id"), record["promoted_at"],
            record["passed_validation"], record.get("drop_reason"),
            record.get("drop_count", 0), record.get("object_pointer"),
            record["object_expires_at"], record.get("payload_state", "present"),
            record["conclusion_digest"], record.get("item_count", 0),
        ))
        self.connection.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Spec 067 promotion pipeline")
    parser.add_argument("--shard", required=True, help="local promotion NDJSON")
    parser.add_argument("--items", required=True, help="JSON object keyed by run_id")
    parser.add_argument("--workdir", default="/tmp/agentii-promotion")
    args = parser.parse_args(argv)

    items_by_run = json.loads(Path(args.items).read_text(encoding="utf-8"))
    count = promote_batch(
        Path(args.shard),
        items_by_run,
        upload=R2Uploader(),
        insert=NeonInserter(),
        workdir=Path(args.workdir),
    )
    print(json.dumps({"published": count}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
