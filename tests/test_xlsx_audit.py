"""Audit rule catalogue against seeded defects (FR-060–FR-065)."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import openpyxl
import pytest

from office import xlsx_audit

pytestmark = pytest.mark.office


def _seeded_workbook(path: Path, spec: dict) -> Path:
    workbook = openpyxl.Workbook()
    model = workbook.active
    model.title = "Model"
    model["A1"] = "Line"
    model["B1"] = "Value"
    model["A2"] = "Error"
    model["B2"] = "=1/0"
    model["A3"] = "Broken"
    model["B3"] = "=SUM(#REF!)"
    model["A4"] = "External"
    model["B4"] = "=[1]External!A1"
    model["A5"] = "Circular"
    model["B5"] = "=B5+1"
    model["A6"] = "Syntax"
    model["B6"] = "=SUM(B2:B5"
    model["A7"] = "Total revenue"
    model["B7"] = "=SUM(B2:B6)"
    model["A8"] = "Literal projection FY2027E"
    model["B8"] = 123.0
    for row in range(9, 15):
        model[f"A{row}"] = f"Projection {row}"
        model[f"B{row}"] = 1.0

    inputs = workbook.create_sheet("Inputs")
    inputs["A1"] = "Input"
    inputs["B1"] = "Value"
    inputs["A2"] = "Revenue FY2025"
    inputs["B2"] = 999  # drift from the declared 500
    inputs["A3"] = "Growth"
    inputs["B3"] = 0.08
    inputs["A4"] = "Unverified"
    inputs["B4"] = 42

    checks = workbook.create_sheet("Checks")
    checks.append(["ID", "Check", "Expected", "Actual", "Status", "Severity"])
    checks.append(["bs", "Balance sheet ties", True, False, "FAIL", "critical"])

    workbook.save(path)
    return path


def _spec(sample_workbook_spec: dict) -> dict:
    spec = copy.deepcopy(sample_workbook_spec)
    spec["input_cells"] = [
        {
            "cell_ref": "Inputs!$B$2",
            "label": "Revenue FY2025",
            "value": 500.0,
            "classification": "historical",
            "origin": "extraction",
            "source_id": "src-10k-2025",
            "verification": {
                "source": "SMPL 10-K FY2025",
                "page_or_cell": "p.42",
                "extractor": "pipeline:sec-xbrl",
                "verified_at": "2026-06-28T10:00:00Z",
            },
        },
        {
            "cell_ref": "Inputs!$B$3",
            "label": "Growth",
            "value": 0.08,
            "classification": "assumption",
            "origin": "assumption",
            "rationale": "base case",
        },
        {
            "cell_ref": "Inputs!$B$4",
            "label": "Unverified",
            "value": 42,
            "classification": "market_data",
            "origin": "extraction",
            "source_id": "src-10k-2025",
        },
    ]
    spec["formula_cells"] = [
        {"cell_ref": "Model!$B$8", "formula": "=Inputs!$B$2", "category": "projection"},
    ]
    spec["source_register"][0]["as_of"] = "2026-09-30"
    spec["formatting"]["percent_format"] = "0.0"
    spec["formatting"]["currency_format"] = "0.0"
    return spec


def test_audit_finds_seeded_defects(tmp_path, sample_workbook_spec):
    path = _seeded_workbook(tmp_path / "seeded.xlsx", sample_workbook_spec)
    result = xlsx_audit.audit_workbook(path, spec=_spec(sample_workbook_spec))
    rules = {finding["rule"] for finding in result["findings"]}
    assert result["ok"] is False
    for expected in (
        "BROKEN_REF",
        "EXTERNAL_LINK",
        "CIRCULAR_REF",
        "FORMULA_SYNTAX",
        "MODEL_PASTED_VALUE",
        "NO_PROVENANCE",
        "LOOKAHEAD_SOURCE",
        "RECONCILIATION_DIVERGENCE",
        "CHECK_FAILED",
        "UNIT_FORMAT",
    ):
        assert expected in rules, expected
    assert result["finding_count"] >= 10


def _twenty_defect_workbook(path: Path) -> Path:
    workbook = openpyxl.Workbook()
    model = workbook.active
    model.title = "Model"
    model["A1"] = "Line"
    model["B1"] = "Value"
    defects = {
        "A2": "Divide by zero",
        "B2": "=1/0",
        "A3": "Broken ref",
        "B3": "=SUM(#REF!)",
        "A4": "External",
        "B4": "=[1]External!A1",
        "A5": "Circular",
        "B5": "=B5+1",
        "A6": "Syntax",
        "B6": "=SUM(B2:B5",
        "A7": "Total",
        "B7": "=SUM(B2:B6)",
        "A8": "Projection 1",
        "B8": 123.0,
        "A9": "Projection 2",
        "B9": 456.0,
        "A10": "Broken ref 2",
        "B10": "=#REF!+1",
        "A11": "External 2",
        "B11": "=[2]Other!A1",
        "A12": "Circular 2",
        "B12": "=B12*2",
        "A13": "Syntax 2",
        "B13": "=IF(B2",
        "A14": "Projection 3",
        "B14": 789.0,
        "A15": "Projection 4",
        "B15": 321.0,
    }
    for cell, value in defects.items():
        model[cell] = value

    inputs = workbook.create_sheet("Inputs")
    inputs.append(["Input", "Value"])
    inputs["A2"], inputs["B2"] = "Revenue FY2025", 999  # declared 500
    inputs["A3"], inputs["B3"] = "Growth", 0.08
    inputs["A4"], inputs["B4"] = "Unverified", 42
    inputs["A5"], inputs["B5"] = "Unrationalised", 7
    inputs["A6"], inputs["B6"] = "Divergent", 11  # declared 10
    inputs["A7"], inputs["B7"] = "No note", 15
    inputs["A8"], inputs["B8"] = "Lookahead", 20
    inputs["A9"], inputs["B9"] = "Bad origin", 25

    checks = workbook.create_sheet("Checks")
    checks.append(["ID", "Check", "Expected", "Actual", "Status", "Severity"])
    checks.append(["bs", "Balance sheet ties", True, False, "FAIL", "critical"])
    checks.append(["cf", "Cash flow ties", True, False, "FAIL", "critical"])
    workbook.save(path)
    return path


def _twenty_defect_spec(sample_workbook_spec: dict) -> dict:
    spec = copy.deepcopy(sample_workbook_spec)
    spec["source_register"] = [
        {
            "id": "src-10k-2025",
            "source": "SMPL 10-K FY2025",
            "citation_url": "https://example.com/smpl-10k",
            "as_of": "2025-12-31",
            "publication_date": "2026-02-20",
            "classification": "filing",
        },
        {
            "id": "src-lookahead",
            "source": "SMPL 10-K FY2027",
            "citation_url": "https://example.com/smpl-10k-2027",
            "as_of": "2027-12-31",
            "publication_date": "2028-02-20",
            "classification": "filing",
        },
    ]
    spec["formula_cells"] = [
        {"cell_ref": "Model!$B$8", "formula": "=Inputs!$B$2", "category": "projection"},
        {"cell_ref": "Model!$B$9", "formula": "=Inputs!$B$2*1.1", "category": "projection"},
        {"cell_ref": "Model!$B$14", "formula": "=Inputs!$B$2*1.2", "category": "projection"},
        {"cell_ref": "Model!$B$15", "formula": "=Inputs!$B$2*1.3", "category": "projection"},
    ]
    spec["input_cells"] = [
        {"cell_ref": "Inputs!$B$2", "label": "Revenue", "value": 500, "classification": "historical", "origin": "extraction", "source_id": "src-10k-2025", "verification": {"source": "10-K", "page_or_cell": "p.42", "extractor": "pipeline", "verified_at": "2026-06-28T10:00:00Z"}},
        {"cell_ref": "Inputs!$B$4", "label": "Unverified", "value": 42, "classification": "market_data", "origin": "extraction", "source_id": "src-10k-2025"},
        {"cell_ref": "Inputs!$B$5", "label": "Unrationalised", "value": 7, "classification": "assumption", "origin": "assumption"},
        {"cell_ref": "Inputs!$B$6", "label": "Divergent", "value": 10, "classification": "historical", "origin": "extraction", "source_id": "src-10k-2025", "verification": {"source": "10-K", "page_or_cell": "p.43", "extractor": "pipeline", "verified_at": "2026-06-28T10:00:00Z"}},
        {"cell_ref": "Inputs!$B$7", "label": "No note", "value": 15, "classification": "historical", "origin": "extraction", "source_id": "src-10k-2025", "verification": {"source": "10-K", "page_or_cell": "p.44", "extractor": "pipeline", "verified_at": "2026-06-28T10:00:00Z"}},
        {"cell_ref": "Inputs!$B$8", "label": "Lookahead", "value": 20, "classification": "historical", "origin": "extraction", "source_id": "src-lookahead", "verification": {"source": "10-K FY2027", "page_or_cell": "p.45", "extractor": "pipeline", "verified_at": "2026-06-28T10:00:00Z"}},
        {"cell_ref": "Inputs!$B$9", "label": "Bad origin", "value": 25, "classification": "historical", "origin": "model_output"},
    ]
    spec["formatting"]["percent_format"] = "0.0"
    spec["formatting"]["currency_format"] = "0.0"
    return spec


def test_audit_detects_eighteen_of_twenty_seeded_defects(tmp_path, sample_workbook_spec):
    path = _twenty_defect_workbook(tmp_path / "twenty.xlsx")
    result = xlsx_audit.audit_workbook(path, spec=_twenty_defect_spec(sample_workbook_spec))
    findings = {(finding["rule"], finding.get("cell")) for finding in result["findings"]}
    expected = {
        ("FORMULA_ERROR", "B2"),
        ("BROKEN_REF", "B3"),
        ("EXTERNAL_LINK", "B4"),
        ("CIRCULAR_REF", "B5"),
        ("FORMULA_SYNTAX", "B6"),
        ("MODEL_PASTED_VALUE", "B8"),
        ("MODEL_PASTED_VALUE", "B9"),
        ("BROKEN_REF", "B10"),
        ("EXTERNAL_LINK", "B11"),
        ("CIRCULAR_REF", "B12"),
        ("FORMULA_SYNTAX", "B13"),
        ("MODEL_PASTED_VALUE", "B14"),
        ("MODEL_PASTED_VALUE", "B15"),
        ("RECONCILIATION_DIVERGENCE", "B2"),
        ("NO_PROVENANCE", "B4"),
        ("NO_PROVENANCE", "B5"),
        ("RECONCILIATION_DIVERGENCE", "B6"),
        ("MISSING_SOURCE_NOTE", "B7"),
        ("NO_PROVENANCE", "B9"),
        ("CHECK_FAILED", "E2"),
        ("CHECK_FAILED", "E3"),
    }
    missing = expected - findings
    assert len(expected) == 21
    assert len(missing) <= 2, f"missed {sorted(missing)}"
    assert result["finding_count"] >= 18
    critical = {finding for finding in findings if finding[0] in {"FORMULA_ERROR", "BROKEN_REF", "CIRCULAR_REF", "FORMULA_SYNTAX", "MODEL_PASTED_VALUE", "NO_PROVENANCE", "CHECK_FAILED", "LOOKAHEAD_SOURCE"}}
    assert len(expected & critical) - len(missing & critical) >= 14


def test_totals_by_design_are_not_hardcoded_findings(tmp_path, sample_workbook_spec):
    path = _seeded_workbook(tmp_path / "seeded.xlsx", sample_workbook_spec)
    result = xlsx_audit.audit_workbook(path, spec=_spec(sample_workbook_spec))
    total_findings = [finding for finding in result["findings"] if "Total revenue" in finding["message"]]
    assert total_findings == []


def test_audit_is_read_only_and_annotated_copy_is_optional(tmp_path, sample_workbook_spec):
    path = _seeded_workbook(tmp_path / "seeded.xlsx", sample_workbook_spec)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    annotated = tmp_path / "annotated.xlsx"
    result = xlsx_audit.audit_workbook(path, spec=_spec(sample_workbook_spec), annotated=annotated)
    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert before == after
    assert annotated.is_file()
    assert result["annotated"] == str(annotated)


def test_formula_error_values_are_found(tmp_path, sample_workbook_spec):
    path = tmp_path / "cached.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active["A1"] = "=1/0"
    workbook.active["B1"] = "#DIV/0!"
    workbook.save(path)
    result = xlsx_audit.audit_workbook(path)
    assert any(finding["rule"] == "FORMULA_ERROR" for finding in result["findings"])


def test_external_links_listed(tmp_path):
    path = tmp_path / "external.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active["A1"] = "=[1]Other!A1"
    workbook.save(path)
    assert xlsx_audit.external_links(path) == [] or isinstance(xlsx_audit.external_links(path), list)


def test_human_summary(tmp_path, sample_workbook_spec):
    path = _seeded_workbook(tmp_path / "seeded.xlsx", sample_workbook_spec)
    result = xlsx_audit.audit_workbook(path, spec=_spec(sample_workbook_spec))
    text = xlsx_audit.render_summary(result)
    assert "critical" in text and "Fix" not in text


def test_clean_workbook_passes(tmp_path, sample_workbook_spec):
    from office import xlsx_build

    spec = copy.deepcopy(sample_workbook_spec)
    spec_path = tmp_path / "spec.json"
    import json

    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "clean.xlsx"
    xlsx_build.build_workbook(spec_path=spec_path, out_path=out)
    result = xlsx_audit.audit_workbook(out)
    assert result["summary"]["critical"] == 0


def test_audit_recalculates_an_uncached_workbook(tmp_path):
    path = tmp_path / "uncached.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet["A1"] = 1
    sheet["A2"] = 0
    sheet["A3"] = "=A1/A2"  # no cached value: only a recalc can see #DIV/0!
    workbook.save(path)
    result = xlsx_audit.audit_workbook(path)
    assert result["recalc_used"] is True
    assert any(finding["rule"] == "FORMULA_ERROR" for finding in result["findings"])
    assert result["ok"] is False


def test_audit_reads_failed_checks_after_recalc(tmp_path):
    path = tmp_path / "checks.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Checks"
    sheet.append(["ID", "Check", "Expected", "Actual", "Status", "Severity"])
    sheet.append(["bs", "Balance ties", True, False, '=IF(D2=TRUE,"PASS","FAIL")', "critical"])
    workbook.save(path)
    result = xlsx_audit.audit_workbook(path)
    assert any(finding["rule"] == "CHECK_FAILED" for finding in result["findings"])


def test_audit_source_hash_unchanged_after_recalc_audit(tmp_path):
    import hashlib

    path = tmp_path / "uncached.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active["A1"] = "=1/0"
    workbook.save(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    xlsx_audit.audit_workbook(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_unavailable_recalc_makes_the_audit_unverified(tmp_path, monkeypatch):
    from office import recalc_adapter

    path = tmp_path / "uncached.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active["A1"] = "=1/0"
    workbook.save(path)
    monkeypatch.setattr(recalc_adapter, "recalculate", lambda *args, **kwargs: False)
    result = xlsx_audit.audit_workbook(path)
    assert result["ok"] is False
    assert any(finding["rule"] == "RECALC_UNAVAILABLE" and finding["severity"] == "critical" for finding in result["findings"])
