"""Performance budgets have recorded evidence, or are explicitly not run (T199)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.office, pytest.mark.acceptance]

KIT = Path(__file__).resolve().parents[1]
GATE = KIT / "tests" / "fixtures" / "office" / "gates" / "gate-x-perf.json"


def test_perf_evidence_record_is_measured():
    if not GATE.is_file():
        pytest.skip("perf evidence not generated; run scripts/office/perf_evidence.py")
    record = json.loads(GATE.read_text(encoding="utf-8"))
    assert record["ok"] is True, record
    assert record["fixtures"].startswith("generated")
    assert set(record["budgets"]) == set(record["measured_seconds"])
    for key, budget in record["budgets"].items():
        assert record["measured_seconds"][key] <= budget, (key, record["measured_seconds"][key], budget)
    assert record["deterministic_rerun"] is True
