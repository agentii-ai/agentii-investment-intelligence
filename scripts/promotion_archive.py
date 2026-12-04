#!/usr/bin/env python3
"""Spec 067 FR-023 — encode the item-level promotion payload as Parquet.

The local write path is NDJSON; the R2 archive is a Parquet object. This module
keeps the actual Parquet encoding in the kit so the TypeScript transport receives
bytes it can PUT without pretending JSONL is Parquet.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable


def encode_parquet(items: Iterable[dict[str, Any]], destination: Path) -> int:
    """Write one row per promoted figure and return the row count."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = [
        {
            "figure_id": str(item.get("figure_id", "")),
            "verdict": str(item.get("verdict", "")),
            "payload_json": json.dumps(
                item.get("payload") or {}, sort_keys=True, separators=(",", ":")
            ),
        }
        for item in items
    ]
    table = pa.Table.from_pylist(rows, schema=pa.schema([
        ("figure_id", pa.string()),
        ("verdict", pa.string()),
        ("payload_json", pa.string()),
    ]))
    destination.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, destination)
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Spec 067 promotion Parquet encoder")
    parser.add_argument("--items", required=True, help="JSON array of promotion items")
    parser.add_argument("--out", required=True, help="destination .parquet path")
    args = parser.parse_args(argv)
    items = json.loads(Path(args.items).read_text(encoding="utf-8"))
    count = encode_parquet(items, Path(args.out))
    print(json.dumps({"rows": count, "out": args.out}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
