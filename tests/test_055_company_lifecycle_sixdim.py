"""Spec 055 Phase 17 — Biotech Stock Review 1.0 six-dimension tests (T152–T164).

Covers the 1.0 data JSON contract, the prepare.js validation port, the generator asset copy,
the frozen CRNX six-dimension golden fixture + comparison, and the `market_data_stage: early`
registry state (company-lifecycle-report only).
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT.parent / "specs" / "055-med-pharm-vertical"
FIXTURE = SPEC / "fixtures" / "company-lifecycle-six-dim"
REFERENCE = SPEC / "fixtures" / "Biotech Stock Review 1.0"
SKILL = (ROOT / "plugins" / "vertical-plugins" / "bio-pharm" / "skills" / "agentii"
         / "company-lifecycle-report")
ASSETS = SKILL / "assets" / "biotech-stock-review"

sys.path.insert(0, str(ROOT / "scripts"))
import company_lifecycle_sixdim_compare as sdc  # noqa: E402
import company_lifecycle_validate as clv  # noqa: E402


def _doc() -> dict:
    return json.loads((FIXTURE / "CRNX_六维复盘数据.json").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- T152 contracts


def test_data_json_contract_present_and_mirrored():
    spec_doc = SPEC / "contracts" / "company-lifecycle-data-json.md"
    kit_doc = ROOT / "contracts" / "company-lifecycle-data-json.md"
    assert spec_doc.is_file() and kit_doc.is_file()
    assert spec_doc.read_bytes() == kit_doc.read_bytes()
    assert "Biotech Stock Review 1.0" in spec_doc.read_text(encoding="utf-8")


def test_view_model_contract_marked_legacy():
    text = (SPEC / "contracts" / "company-lifecycle-view-model.md").read_text(encoding="utf-8")
    assert "LEGACY" in text and "retired" in text


def test_code_vocabulary_1_0():
    vocab = clv.load_code_vocabulary()
    assert set(vocab) == {"A", "Q", "B", "C", "D", "E"}
    assert {"CT_POST", "CT_START", "CT_PRIMARY", "CT_END", "CT_RESULTS", "CT_STOP"} <= vocab["A"]
    assert {"DATA", "FDA_HISTORY", "EXUS", "ODD", "SITE"} <= vocab["A"]
    assert {"CALL", "PLAN", "CANCEL", "FILING"} <= vocab["Q"]
    assert "EARNINGS" in vocab["E"]
    assert {"NEGOTIATE", "CLEAR", "LITIGATION"} <= vocab["D"]
    assert "UPDATE" in vocab["A"] and "UPDATE" in vocab["C"] and "UPDATE" in vocab["D"]
    assert "NOT_A_CODE" not in vocab["A"]


# --------------------------------------------------------------------------- T159 golden fixture


def test_crnx_golden_fixture_manifest():
    manifest = json.loads((FIXTURE / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "agentii-golden-fixture-snapshot/1"
    assert manifest["snapshot"] == "company-lifecycle-six-dim"
    assert manifest["baseline_ticker"] == "CRNX"
    assert manifest["file_count"] == 4 == len(manifest["files"])
    for entry in manifest["files"]:
        p = FIXTURE / entry["path"]
        assert p.is_file(), entry["path"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == entry["sha256"]
        assert p.stat().st_size == entry["bytes"]


def test_crnx_snapshot_profile():
    doc = _doc()
    assert doc["ticker"] == "CRNX"
    assert len(doc["daily"]["series"]) == 2041
    assert len(doc["earnings"]) == 33
    assert len(doc["events"]) == 452
    assert len(doc["programs"]) == 19
    assert len(doc["trials"]) == 19
    groups = {}
    for e in doc["events"]:
        groups[e["group"]] = groups.get(e["group"], 0) + 1
    assert groups["E"] == 33
    assert groups["A"] == 266


def test_crnx_snapshot_validates_1_0():
    assert clv.validate_company_json_1_0(_doc()) == []


# --------------------------------------------------------------------------- T153 validation port


def test_ohlcv_invariant_rejected():
    doc = _doc()
    doc["daily"]["series"][0][2] = 1.0  # high < max(open, close)
    errs = clv.validate_company_json_1_0(doc)
    assert any("OHLCV" in e for e in errs), errs


def test_ohlcv_order_and_window_rejected():
    doc = _doc()
    doc["daily"]["series"][1], doc["daily"]["series"][0] = doc["daily"]["series"][0], doc["daily"]["series"][1]
    errs = clv.validate_company_json_1_0(doc)
    assert any("out of bounds, duplicated or out of order" in e for e in errs), errs


def test_duplicate_earnings_release_rejected():
    doc = _doc()
    doc["earnings"][1]["release"] = doc["earnings"][0]["release"]
    errs = clv.validate_company_json_1_0(doc)
    assert any("duplicate release date" in e for e in errs), errs


def test_earnings_mark_and_session_rules():
    assert clv.earnings_mark(-2.41, -0.29, 2) == "-"
    assert clv.earnings_mark(1.0, 1.0, 2) == "*"
    assert clv.earnings_mark(1.01, 1.0, 2) == "+"
    assert clv.earnings_mark(None, 1.0, 2) is None
    assert clv.derive_session("08:00") == "盘前"
    assert clv.derive_session("12:00") == "盘中"
    assert clv.derive_session("17:00") == "盘后"
    assert clv.derive_session("") == ""
    doc = _doc()
    doc["earnings"][0]["epsMark"] = "+"
    assert any("epsMark" in e for e in clv.validate_company_json_1_0(doc))
    doc = _doc()
    rt = next(r for r in doc["earnings"] if r.get("releaseTime"))
    rt["session"] = "盘中" if rt["session"] != "盘中" else "盘后"
    assert any("session" in e for e in clv.validate_company_json_1_0(doc))


def test_b_kind_default_and_netm_periodamount():
    assert clv.default_b_kind("FOO") == "FO"
    assert clv.default_b_kind("P0X") == "PIPE"
    assert clv.default_b_kind("ATM") == "ATM"
    assert clv.default_b_kind("IPO") == "IPO"
    assert clv.default_b_kind("X") == "OTHER"
    doc = _doc()
    b = next(e for e in doc["events"] if e["group"] == "B")
    b["netM"] = 10.0
    b["periodAmount"] = 5.0
    assert any("mutually exclusive" in e for e in clv.validate_company_json_1_0(doc))


def test_highlight_requires_existing_announcement():
    doc = _doc()
    doc["highlights"] = [["2017-01-01", "H", "", "A"]]
    errs = clv.validate_company_json_1_0(doc)
    assert any("highlights" in e for e in errs), errs


def test_off_vocabulary_code_rejected_and_raw_ct_accepted():
    doc = _doc()
    assert any(e["code"].startswith("CT_") for e in doc["events"])
    assert any(e["code"] == "DATA" for e in doc["events"])
    doc["events"][0]["code"] = "NOT_A_CODE"
    assert any("vocabulary" in e for e in clv.validate_company_json_1_0(doc))


def test_dates_markers_derived():
    dates = clv.derive_dates(_doc())
    labels = [label for _, label in dates]
    assert labels[0] == "首日交易"
    assert "FDA 批准" in labels
    assert "并购交割" in labels
    assert all(d for d, _ in dates)


# --------------------------------------------------------------------------- T154 generator assets


def test_assets_biotech_stock_review_copied():
    for name in ("review.html", "generate.cjs", "prepare.js", "entry.html", "新公司空白数据.json"):
        assert (ASSETS / name).is_file(), name
    # byte-identical to the frozen 1.0 reference
    assert (ASSETS / "review.html").read_bytes() == (REFERENCE / "工具" / "review.html").read_bytes()
    assert (ASSETS / "prepare.js").read_bytes() == (REFERENCE / "工具" / "prepare.js").read_bytes()
    assert (ASSETS / "generate.cjs").read_bytes() == (REFERENCE / "工具" / "generate.cjs").read_bytes()
    assert (ASSETS / "新公司空白数据.json").read_bytes() == (REFERENCE / "新公司空白数据.json").read_bytes()


def test_generate_cjs_roundtrip(tmp_path):
    if shutil.which("node") is None:
        pytest.skip("node not available")
    out = tmp_path / "review.html"
    proc = subprocess.run(
        ["node", str(ASSETS / "generate.cjs"), str(FIXTURE / "CRNX_六维复盘数据.json"), str(out)],
        capture_output=True, text=True, timeout=120, cwd=str(ASSETS))
    assert proc.returncode == 0, proc.stderr
    html = out.read_text(encoding="utf-8")
    assert 'id="payload"' in html
    assert "Biotech Stock Review 1.0" in html


# --------------------------------------------------------------------------- T160 six-dim compare


def test_sixdim_compare_self_check():
    res = sdc.compare(run_generator=False)
    t = res["totals"]
    assert res["self_check"] is True
    assert res["events"]["baseline_events"] == 452
    assert res["events"]["matched"] == 452
    assert res["events"]["match_rate"] == 1.0
    assert res["daily"]["matched"] == 2041
    assert res["earnings"]["matched"] == 33
    assert res["programs"]["match"] is True
    assert res["trials"]["match"] is True
    assert res["validation"]["ok"] is True
    assert t["all_ok"] is True


def test_sixdim_compare_detects_difference(tmp_path):
    doc = _doc()
    doc["events"] = doc["events"][1:]
    cand = tmp_path / "cand.json"
    cand.write_text(json.dumps(doc), encoding="utf-8")
    res = sdc.compare(candidate=cand, run_generator=False)
    assert res["events"]["matched"] == 451
    assert res["events"]["match_rate"] < 1.0
    assert res["totals"]["all_ok"] is False


# --------------------------------------------------------------------------- T163 market_data_stage


def _skill_frontmatter() -> dict:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    _, fm, _body = text.split("---", 2)
    return yaml.safe_load(fm) or {}


def test_skill_market_data_stage_early():
    meta = _skill_frontmatter()
    assert meta.get("market_data_stage") == "early"
    assert "get_price_history" in (meta.get("allowed_tools") or [])


def test_registry_modes_early_only_company_lifecycle():
    reg = yaml.safe_load((ROOT / "skill-registry.yaml").read_text(encoding="utf-8"))
    by_name = {s["skill_name"]: s for s in reg["skills"]}
    cl = by_name["company-lifecycle-report"]
    assert cl["market_data_stage"] == "early"
    assert [m["market_data_stage"] for m in cl["modes"]] == ["early", "early", "early"]
    others = [s for s in reg["skills"] if s.get("vertical") == "bio-pharm"
              and s["skill_name"] != "company-lifecycle-report"]
    assert len(others) == 18
    for s in others:
        assert s.get("market_data_stage") == "none", s["skill_name"]
        for m in s.get("modes") or []:
            assert m.get("market_data_stage") == "none", (s["skill_name"], m)
