"""Spec 067 US2/FR-009d — source-set audit."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from source_set_audit import SourceRecord, audit_sources  # noqa: E402


def test_three_copies_collapse_to_one_effective_source():
    h = "a" * 64
    audit = audit_sources([
        SourceRecord("a", content_hash=h, document_id="press-release"),
        SourceRecord("b", content_hash=h, document_id="press-release"),
        SourceRecord("c", content_hash=h, document_id="press-release"),
    ])
    assert audit.input_count == 3
    assert audit.retained_count == 1
    assert audit.dropped_count == 2
    assert audit.effective_source_count == 1
    assert audit.drop_reasons["duplicate"] == 2


def test_counts_add_up_and_unreadable_sources_drop():
    audit = audit_sources([
        SourceRecord("a", content_hash="a" * 64, document_id="a"),
        SourceRecord("b", readable=False),
        SourceRecord("c", malformed=True),
    ])
    assert audit.retained_count + audit.dropped_count == audit.input_count == 3
    assert audit.drop_reasons["unreadable"] == 1
    assert audit.drop_reasons["malformed"] == 1


def test_derivative_sources_do_not_count():
    audit = audit_sources([
        SourceRecord("base", content_hash="a" * 64, document_id="base"),
        SourceRecord("copy", content_hash="b" * 64, document_id="copy", derivative_of="base"),
    ])
    assert audit.retained_count == 1
    assert audit.effective_source_count == 1
    assert audit.drop_reasons["derivative"] == 1


def test_missing_source_is_dropped_with_a_reason():
    audit = audit_sources([
        SourceRecord(None),
        SourceRecord("doc-a", content_hash="a" * 64, document_id="doc-a"),
    ])
    assert audit.input_count == 2
    assert audit.retained_count == 1
    assert audit.dropped_count == 1
    assert audit.drop_reasons["missing"] == 1
