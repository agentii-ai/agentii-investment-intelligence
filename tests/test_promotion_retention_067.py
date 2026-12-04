"""Spec 067 US5 — retention, expiry and owner-only access."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from promotion import (  # noqa: E402
    accessible,
    anonymize_record,
    build_promotion_record,
    expire_record,
    issue_url,
)
from promotion import FigureRecord  # noqa: E402


def _record():
    return build_promotion_record(
        run_id="run-1", user_id="user-1",
        figures=[FigureRecord("f1", "VERIFIED", {"v": 1})],
        object_expires_at="2028-12-03T00:00:00Z",
        promoted_at="2026-12-03T00:00:00Z",
    )


def test_expiry_keeps_index_and_digest_but_drops_pointer():
    expired = expire_record(_record())
    assert expired["payload_state"] == "expired"
    assert expired["object_pointer"] is None
    assert expired["conclusion_digest"]


def test_only_the_owner_gets_a_url():
    record = _record()
    assert accessible(record, "user-1") is True
    assert accessible(record, "user-2") is False
    assert issue_url(record, "user-2", lambda key: f"https://r2/{key}") is None
    assert issue_url(record, "user-1", lambda key: f"https://r2/{key}").startswith("https://r2/")


def test_account_deletion_anonymises_but_keeps_counts():
    deleted = anonymize_record(_record())
    assert deleted["user_id"] is None
    assert deleted["item_count"] == 1
    assert deleted["run_id"] == "run-1"
