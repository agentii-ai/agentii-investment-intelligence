"""Spec 055 T100/T103 — company-lifecycle event-code validation + the 澄屿生物
golden fixture (SC-020: 187 events, 3 programs, window 2019-01-10 → 2026-09-25).

The closed enums come from `contracts/company-event-codes.md`; an unknown
group / code / listingType fails validation.
"""
from __future__ import annotations

import copy
import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import company_lifecycle_validate as clv  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "055" / "company_lifecycle_golden.json"


def _doc() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _days(a: str, b: str) -> int:
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


def test_event_code_contract_parses():
    groups, listing = clv.load_enums()
    assert set(groups) == {"A", "Q", "B", "C", "D"}
    assert all(groups[g] for g in groups), "every group needs a non-empty code enum"
    assert {"IPO", "DISC", "APPROVAL", "CRL"} <= groups["A"]
    assert {"EARNINGS", "FILING"} <= groups["Q"]
    assert {"MA_ANN", "MA_CLOSE", "DELIST"} <= groups["D"]
    assert listing == {"IPO", "de-SPAC", "reverse_merger", "spin_off"}


def test_golden_fixture_validates():
    assert clv.validate_company_json(_doc()) == []


def test_golden_fixture_shape_sc020():
    doc = _doc()
    assert doc["ticker"] == "SIM"
    assert doc["listingType"] == "IPO"
    assert len(doc["events"]) == 187
    assert len(doc["programs"]) == 3
    assert doc["window"]["ipo"] == "2019-01-10"
    assert doc["window"]["lastTrade"] == "2026-09-14"
    assert doc["window"]["close"] == "2026-09-15"
    assert doc["window"]["delist"] == "2026-09-25"
    counts = {}
    for e in doc["events"]:
        counts[e["group"]] = counts.get(e["group"], 0) + 1
    assert counts == {"A": 98, "Q": 60, "B": 12, "C": 10, "D": 7}


def test_golden_fixture_computed_measures():
    doc = _doc()
    by_id = {e["id"]: e for e in doc["events"]}
    ipo = doc["window"]["ipo"]

    # listing-relative day = date − first trade day + 1
    assert _days(ipo, by_id["E002"]["actual"]) + 1 == 1
    assert _days(ipo, by_id["E003"]["actual"]) + 1 == 37
    # disclosure lag = announcement − actual
    assert _days(by_id["E003"]["actual"], by_id["E003"]["announcement"]) == 4
    assert _days(by_id["E097"]["actual"], by_id["E097"]["announcement"]) == 10
    # approval announcement lags the event date by one day (E042)
    assert _days(by_id["E042"]["actual"], by_id["E042"]["announcement"]) == 1
    # M&A duration = close − first formal announcement
    assert _days(by_id["E121"]["announcement"], doc["window"]["close"]) == 159
    # window span (inclusive) = 2,816 days
    assert _days(ipo, doc["window"]["delist"]) + 1 == 2816


def test_unknown_code_fails():
    doc = _doc()
    doc["events"][1]["code"] = "NOT_A_CODE"
    problems = clv.validate_company_json(doc)
    assert any("not in group" in p for p in problems)


def test_unknown_group_fails():
    doc = _doc()
    doc["events"][1]["group"] = "Z"
    assert any("unknown group" in p for p in clv.validate_company_json(doc))


def test_unknown_listing_type_fails():
    doc = _doc()
    doc["listingType"] = "SPAC"
    assert any("listingType" in p for p in clv.validate_company_json(doc))


def test_invalid_stage_fails_by_group():
    doc = _doc()
    q = next(e for e in doc["events"] if e["group"] == "Q")
    q["stage"] = "4.1"  # a DD stage number on a Q row is invalid
    assert any("stage" in p for p in clv.validate_company_json(doc))

    doc = _doc()
    a = next(e for e in doc["events"] if e["group"] == "A" and e["stage"] == "4.1")
    a["stage"] = "nonsense"
    assert any("stage" in p for p in clv.validate_company_json(doc))


def test_invalid_round_fails():
    doc = _doc()
    doc["events"][0]["round"] = 3
    assert any("round" in p for p in clv.validate_company_json(doc))


def test_duplicate_id_fails():
    doc = _doc()
    dup = copy.deepcopy(doc["events"][0])
    doc["events"].append(dup)
    assert any("duplicate id" in p for p in clv.validate_company_json(doc))
