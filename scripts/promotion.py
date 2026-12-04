#!/usr/bin/env python3
"""Spec 067 US5 — promotion is a filter, not a copy.

The durable index is a run-level row (Neon); the item-level record is an archived
object (R2 Parquet). This module contains the host-neutral logic: filter the
figures, build the index record, and enforce retention/deletion/access rules.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import journal


@dataclass
class FigureRecord:
    figure_id: str
    verdict: str
    payload: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None


def filter_figures(figures: list[FigureRecord]) -> tuple[list[FigureRecord], list[FigureRecord]]:
    promoted = [f for f in figures if f.verdict == "VERIFIED"]
    dropped = [f for f in figures if f.verdict != "VERIFIED"]
    return promoted, dropped


def _digest(promoted: list[FigureRecord]) -> str:
    payload = json.dumps(
        [{"figure_id": f.figure_id, "payload": f.payload} for f in promoted],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def build_promotion_record(
    *,
    run_id: str,
    user_id: str,
    figures: list[FigureRecord],
    object_expires_at: str,
    promoted_at: str | None = None,
) -> dict[str, Any]:
    promoted, dropped = filter_figures(figures)
    passed = bool(promoted)
    reasons = sorted({f.reason or f.verdict for f in dropped})
    return {
        "run_id": run_id,
        "user_id": user_id,
        "promoted_at": promoted_at or datetime.now(timezone.utc).isoformat(),
        "passed_validation": passed,
        "drop_reason": ",".join(reasons) if reasons else None,
        "drop_count": len(dropped),
        "object_pointer": f"r2://promotions/{run_id}.parquet" if passed else None,
        "object_expires_at": object_expires_at,
        "payload_state": "present",
        "conclusion_digest": _digest(promoted),
        "item_count": len(promoted),
    }


def expire_record(record: dict[str, Any]) -> dict[str, Any]:
    """The object expired; the index row survives with the digest."""
    out = dict(record)
    out["object_pointer"] = None
    out["payload_state"] = "expired"
    return out


def anonymize_record(record: dict[str, Any]) -> dict[str, Any]:
    """Account deletion keeps the count, drops the identity."""
    out = dict(record)
    out["user_id"] = None
    return out


def accessible(record: dict[str, Any], user_id: str) -> bool:
    return record.get("user_id") == user_id and record.get("payload_state") == "present"


def issue_url(record: dict[str, Any], user_id: str, issuer) -> str | None:
    """Object storage has no RLS; the API issues a URL only after the predicate."""
    if not accessible(record, user_id):
        return None
    return issuer(record["object_pointer"])


def append_promotion_batch(shard_path: Path, records: list[dict[str, Any]]) -> int:
    """Local write path: one O_APPEND line per run, never a Neon row-by-row write."""
    for record in records:
        journal.append_json_line(shard_path, record)
    return len(records)


def read_promotion_batch(shard_path: Path) -> list[dict[str, Any]]:
    if not shard_path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in shard_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def acknowledge_promotion(shard_path: Path, run_ids: set[str]) -> int:
    """Delete a local record only after its promotion is acknowledged.

    Returns the number of records retained (unacknowledged).
    """
    rows = read_promotion_batch(shard_path)
    retained = [row for row in rows if row.get("run_id") not in run_ids]
    if len(retained) == len(rows):
        return len(retained)
    shard_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in retained),
        encoding="utf-8",
    )
    return len(retained)


__all__ = [
    "FigureRecord",
    "filter_figures",
    "build_promotion_record",
    "expire_record",
    "anonymize_record",
    "accessible",
    "issue_url",
    "append_promotion_batch",
    "read_promotion_batch",
    "acknowledge_promotion",
]
