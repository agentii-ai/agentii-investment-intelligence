"""Spec 067 US2 — deterministic figure checks."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from figure_checks import check_independence, check_ratio, check_sum, check_value  # noqa: E402


def test_sum_reconciles_and_reports_both_values():
    result = check_sum(field="current_assets", parts=[1.0, 2.0], total=3.0,
                       source_a="NVDA", source_b="balance-sheet", population="one table", n=2)
    assert result["verdict"] == "VERIFIED"
    assert result["value_a"] == 3.0 and result["value_b"] == 3.0


def test_sum_mismatch_is_refuted_with_mode_and_gap_id():
    result = check_sum(field="current_assets", parts=[1.0, 2.0], total=4.0,
                       source_a="NVDA", source_b="balance-sheet", population="one table", n=2)
    assert result["verdict"] == "REFUTED"
    assert result["failure_mode"] == "VALUE_MISMATCH"
    assert len(result["gap_id"]) == 12


def test_ratio_recomputes_from_source_facts():
    result = check_ratio(field="gross_margin", numerator=40.0, denominator=100.0, reported=0.4,
                         source_a="NVDA", source_b="income-statement", population="one row", n=1)
    assert result["verdict"] == "VERIFIED"


def test_single_effective_source_is_unverified_not_refuted():
    result = check_independence(field="revenue", effective_source_count=1,
                                source_a="NVDA", population="one figure", n=1)
    assert result["verdict"] == "UNVERIFIED"
    assert result["failure_mode"] == "INDEPENDENCE_COLLAPSE"


def test_two_effective_sources_pass():
    result = check_independence(field="revenue", effective_source_count=2,
                                source_a="NVDA", population="one figure", n=1)
    assert result["verdict"] == "VERIFIED"
