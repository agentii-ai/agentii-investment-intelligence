#!/usr/bin/env python3
"""Spec 067 — content-derived ids shared with converge.py.

`gap_id` MUST use the same function as `converge.finding_id`; this module is the
single import point so the gate never grows a second id space.
"""
from __future__ import annotations

import base64
import hashlib
import json
from typing import Any


def decision_id_for(
    *,
    category: str,
    scenario: str,
    reasoning: str,
    outcome: str,
    confidence: float | None,
    valid_at: str,
    period_ids: list[str] | None = None,
    evidence_ids: list[str] | None = None,
) -> str:
    """Content-derived decision id, parity with the shared model helper."""
    canonical: dict[str, Any] = {
        "category": category,
        "scenario": scenario,
        "reasoning": reasoning,
        "outcome": outcome,
        "confidence": confidence,
        "valid_at": valid_at,
        "period_ids": sorted(set(period_ids or [])),
        "evidence_ids": sorted(set(evidence_ids or [])),
    }
    payload = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return "dec_" + base64.b32encode(digest).decode("ascii").rstrip("=")[:26]


def gap_id(entity: str, metric: str, period: str, failure_mode: str) -> str:
    """12-hex content-derived id for a failed check.

    This is the same seed and hash as ``converge.finding_id``. It is duplicated
    here only so the gate does not import converge's report/chart runtime; a
    parity test pins the two implementations together.
    """
    seed = "|".join([entity, metric, period, failure_mode])
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]


__all__ = ["decision_id_for", "gap_id"]
