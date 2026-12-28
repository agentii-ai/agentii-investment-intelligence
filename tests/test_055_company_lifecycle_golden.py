"""Spec 055 Phase 16 — company_lifecycle 077-reference artifacts (T141–T149).

Covers:
- the 055-owned template + view-model contract (schema `agentii-company-lifecycle-view/1`);
- deterministic replay of the view model built from the frozen golden baseline;
- the CT_* canonical mapping validation (phase-4 → phase-3 family + `phase_4` note;
  non-canonical reference bucket);
- the SC-021 golden comparison self-check (event-level match, 1.0);
- no spec-077 runtime path references in the skill assets.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT.parent / "specs" / "055-med-pharm-vertical"
FIXTURE = SPEC / "fixtures" / "golden-5ticker"
SKILL = (ROOT / "plugins" / "vertical-plugins" / "bio-pharm" / "skills" / "agentii"
         / "company-lifecycle-report")

sys.path.insert(0, str(ROOT / "scripts"))
import company_lifecycle_golden_compare as gcc  # noqa: E402
import company_lifecycle_validate as clv  # noqa: E402

sys.path.insert(0, str(SKILL / "scripts"))
from company_lifecycle import html_report, view_model  # noqa: E402

TICKERS = ["RYTM", "CRNX", "VRDN", "SLNO", "INSM"]


def _report(ticker: str) -> dict:
    return json.loads((FIXTURE / ticker / "report.json").read_text(encoding="utf-8"))


def _pending(ticker: str) -> list[dict]:
    path = FIXTURE / ticker / "pending-verification.csv"
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _golden_doc() -> dict:
    path = ROOT / "tests" / "fixtures" / "055" / "company_lifecycle_golden.json"
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- view model + template


def test_view_model_schema_055():
    assert view_model.SCHEMA == "agentii-company-lifecycle-view/1"
    vm = view_model.build(_report("CRNX"), _pending("CRNX"))
    assert vm["schema"] == "agentii-company-lifecycle-view/1"
    for key in ("company", "axis", "groups", "timeline", "density", "disclosureTiming",
                "trialGantt", "programProgress", "matrix", "viewLinks", "measures",
                "method", "pendingSummary"):
        assert key in vm, f"view model missing {key}"


def test_view_model_replay_is_deterministic():
    a = json.dumps(view_model.build(_report("CRNX"), _pending("CRNX")), sort_keys=True)
    b = json.dumps(view_model.build(_report("CRNX"), _pending("CRNX")), sort_keys=True)
    assert a == b
    h1 = hashlib.sha256(a.encode("utf-8")).hexdigest()
    h2 = hashlib.sha256(b.encode("utf-8")).hexdigest()
    assert h1 == h2


def test_template_assets_and_render():
    for name in ("report.html", "report.css", "report.js", "agentii-logo.png",
                 "blank-template.json"):
        assert (SKILL / "assets" / "templates" / name).is_file(), name
    html = html_report.render_report_html(_report("CRNX"), _pending("CRNX"))
    assert 'id="report-data"' in html
    assert "agentii-company-lifecycle-view/1" in html


def test_no_spec_077_path_references():
    bad = []
    for p in SKILL.rglob("*"):
        if p.is_file() and p.suffix in {".py", ".md", ".html", ".js", ".css", ".json"}:
            text = p.read_text(encoding="utf-8", errors="ignore")
            if "specs/077" in text or "specs\\077" in text:
                bad.append(p)
    assert bad == []


# --------------------------------------------------------------------------- golden baseline + compare


def test_golden_fixture_manifest_hashes():
    manifest = json.loads((FIXTURE / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["as_of"] == "2026-12-27"
    assert manifest["tickers"] == TICKERS
    assert manifest["file_count"] == len(manifest["files"])
    for entry in manifest["files"]:
        p = FIXTURE / entry["path"]
        assert p.is_file(), entry["path"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == entry["sha256"]


def test_golden_compare_self_check():
    res = gcc.compare(baseline_dir=FIXTURE)
    assert res["totals"]["tickers_compared"] == 5
    assert res["totals"]["baseline_events"] == 799
    assert res["totals"]["matched"] == 799
    assert res["totals"]["match_rate"] == 1.0
    assert res["coverage_matrix"]["available"] is True
    assert res["coverage_matrix"]["match"] is True
    assert res["gap_owner_checklist"]["rows"] > 0


def test_golden_compare_detects_a_difference(tmp_path):
    rep = _report("CRNX")
    rep["events"] = rep["events"][1:]  # drop one baseline event
    cand = tmp_path / "CRNX"
    cand.mkdir(parents=True)
    (cand / "report.json").write_text(json.dumps(rep), encoding="utf-8")
    res = gcc.compare(baseline_dir=FIXTURE, candidate_dir=tmp_path, tickers=["CRNX"])
    tr = res["tickers"]["CRNX"]
    assert tr["matched"] == tr["baseline_events"] - 1
    assert len(tr["missing"]) == 1
    assert tr["match_rate"] < 1.0


# --------------------------------------------------------------------------- CT_* canonical mapping


def test_ct_to_canonical():
    assert clv.ct_to_canonical("CT_POST") == "DISC"
    assert clv.ct_to_canonical("CT_START", 1) == "FPI1"
    assert clv.ct_to_canonical("CT_PRIMARY", 2) == "END2"
    assert clv.ct_to_canonical("CT_RESULTS", 3) == "RESULT3"
    assert clv.ct_to_canonical("CT_STOP") == "HOLD"
    # phase-4 milestones map to the phase-3 code family
    assert clv.ct_to_canonical("CT_START", 4) == "FPI3"
    assert clv.ct_to_canonical("CT_END", 4) == "END3"
    assert clv.ct_to_canonical("CT_RESULTS", 4) == "RESULT3"
    assert clv.ct_to_canonical("CT_UNKNOWN") is None


def test_raw_ct_code_rejected_in_code():
    doc = _golden_doc()
    ev = next(e for e in doc["events"] if e["group"] == "A")
    ev["code"] = "CT_POST"
    errors = clv.validate_company_json(doc)
    assert any("raw registry code" in e for e in errors), errors


def test_non_canonical_reference_code_rejected():
    doc = _golden_doc()
    ev = next(e for e in doc["events"] if e["group"] == "A")
    ev["code"] = "DATA"
    errors = clv.validate_company_json(doc)
    assert any("non-canonical reference code" in e for e in errors), errors


def test_phase_4_note_requires_phase_3_family():
    doc = _golden_doc()
    ev = next(e for e in doc["events"] if e["group"] == "A")
    ev["code"] = "FPI3"
    ev["note"] = "CT_START; phase_4 (coded as phase-3 family; no phase-4 codes in enum)"
    assert clv.validate_company_json(doc) == []
    ev["code"] = "FPI1"
    errors = clv.validate_company_json(doc)
    assert any("phase_4" in e for e in errors), errors


# --------------------------------------------------------------------------- cross-checks


def test_contract_files_present_and_mirrored():
    assert SPEC.joinpath("contracts", "company-lifecycle-view-model.md").is_file()
    src = SPEC / "contracts" / "company-event-codes.md"
    kit = ROOT / "contracts" / "company-event-codes.md"
    assert src.is_file() and kit.is_file()
    assert src.read_bytes() == kit.read_bytes()
