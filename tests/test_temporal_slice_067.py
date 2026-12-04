"""Spec 067 US2 — period_mention selection and the 8-K 2.02 rule."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
FIXTURES = ROOT / "tests/fixtures/067/temporal"

from temporal_checks import check_8k_period, select_period_mention  # noqa: E402

MENTIONS = [
    {"role": "reported", "period_key": "2026Q3", "page_no": 4,
     "source_quote": "three months ended September 30, 2026"},
    {"role": "comparative", "period_key": "2025Q3", "page_no": 4,
     "source_quote": "three months ended September 30, 2025"},
    {"role": "guidance", "period_key": "2026Q4", "page_no": 9,
     "source_quote": "we expect fourth quarter revenue"},
]


def test_select_by_role():
    selected = select_period_mention(MENTIONS, period_role="reported")
    assert selected["period_key"] == "2026Q3"
    assert selected["source_quote"] == "three months ended September 30, 2026"


def test_select_by_bound_mention_preserves_page_identity():
    selected = select_period_mention(
        MENTIONS, bound={"page_no": 9, "source_quote": "fourth quarter"}
    )
    assert selected["period_key"] == "2026Q4"
    assert selected["page_no"] == 9


def test_no_match_is_none_not_a_document_label():
    assert select_period_mention(MENTIONS, period_role="forecast") is None
    assert select_period_mention([], period_role="reported") is None


def test_8k_202_allows_candidate_and_502_disallows():
    assert check_8k_period("8-K", item="2.02", has_fiscal_period=True)["verdict"] == "VERIFIED"
    assert check_8k_period("8-K", item="2.02", has_fiscal_period=False)["verdict"] == "UNVERIFIED"
    assert check_8k_period("8-K", item="5.02", has_fiscal_period=True)["verdict"] == "REFUTED"
    assert check_8k_period("8-K", item=None, has_fiscal_period=True)["verdict"] == "UNVERIFIED"
    assert check_8k_period("5.02", has_fiscal_period=True)["verdict"] == "REFUTED"
    assert check_8k_period("7.01", has_fiscal_period=False)["verdict"] == "VERIFIED"
    assert check_8k_period("6-K", has_fiscal_period=True)["verdict"] == "REFUTED"


def test_temporal_fixtures_are_loadable():
    page = json.loads((FIXTURES / "10q_page.json").read_text())
    assert select_period_mention(page, period_role="reported")["period_key"] == "2026Q3"
    assert json.loads((FIXTURES / "no_period.json").read_text()) == []
    assert json.loads((FIXTURES / "8k_202.json").read_text())["item"] == "2.02"
    assert json.loads((FIXTURES / "5_02.json").read_text())["item"] == "5.02"
    assert json.loads((FIXTURES / "6k.json").read_text())["form_type"] == "6-K"
