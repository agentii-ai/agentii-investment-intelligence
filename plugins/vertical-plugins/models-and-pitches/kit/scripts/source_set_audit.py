#!/usr/bin/env python3
"""Spec 067 FR-009d — deterministic source-set audit.

Runs before figure checks. It does not call a model. Duplicate and derivative
sources collapse; missing/malformed/unreadable sources are dropped with a reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


DROP_REASONS = ("missing", "malformed", "duplicate", "derivative", "unreadable", "out_of_scope")


@dataclass
class SourceRecord:
    source_id: str | None = None
    content_hash: str | None = None
    document_id: str | None = None
    derivative_of: str | None = None
    readable: bool = True
    malformed: bool = False
    in_scope: bool = True

    @classmethod
    def from_mapping(cls, row: dict[str, Any]) -> "SourceRecord":
        """Build from a raw frontmatter row; unknown keys are ignored."""
        return cls(**{key: row.get(key) for key in (
            "source_id", "content_hash", "document_id", "derivative_of",
            "readable", "malformed", "in_scope",
        ) if key in row})


@dataclass
class AuditResult:
    input_count: int = 0
    retained_count: int = 0
    dropped_count: int = 0
    drop_reasons: dict[str, int] = field(default_factory=dict)
    effective_source_count: int = 0
    retained: list[str] = field(default_factory=list)

    def as_dict(
        self,
        policy_version: str = "source-set-audit/v1",
        *,
        audited_at: str = "unknown",
    ) -> dict[str, Any]:
        return {
            "input_count": self.input_count,
            "retained_count": self.retained_count,
            "dropped_count": self.dropped_count,
            "drop_reasons": [
                {"reason": reason, "count": count, "examples": []}
                for reason, count in sorted(self.drop_reasons.items())
            ],
            "effective_source_count": self.effective_source_count,
            "audited_at": audited_at,
            "policy_version": policy_version,
        }


def audit_sources(sources: list[SourceRecord]) -> AuditResult:
    result = AuditResult(input_count=len(sources))
    seen_hashes: set[str] = set()
    seen_ids: set[str] = set()

    def drop(reason: str) -> None:
        result.dropped_count += 1
        result.drop_reasons[reason] = result.drop_reasons.get(reason, 0) + 1

    for src in sources:
        if not src.source_id:
            drop("missing")
            continue
        if src.source_id in seen_ids:
            drop("duplicate")
            continue
        seen_ids.add(src.source_id)
        if not src.in_scope:
            drop("out_of_scope")
            continue
        if not src.readable:
            drop("unreadable")
            continue
        if src.malformed:
            drop("malformed")
            continue
        if src.derivative_of:
            drop("derivative")
            continue
        if src.content_hash and src.content_hash in seen_hashes:
            drop("duplicate")
            continue
        if src.content_hash:
            seen_hashes.add(src.content_hash)
        result.retained.append(src.source_id)
        result.retained_count += 1

    # Effective sources collapse by document identity as well as by content hash.
    docs = {
        (src.document_id or src.source_id)
        for src in sources
        if src.source_id in result.retained
    }
    result.effective_source_count = len(docs)
    return result


__all__ = ["SourceRecord", "AuditResult", "audit_sources", "DROP_REASONS"]
