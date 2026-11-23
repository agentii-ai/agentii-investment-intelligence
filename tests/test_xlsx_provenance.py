"""As-of cutoff, three numeric origins and look-ahead (FR-009, FR-058)."""
from __future__ import annotations

import copy

import pytest

from office import xlsx_provenance
from office.paths import GateError

pytestmark = pytest.mark.office


def test_as_of_passes_within_cutoff(sample_workbook_spec):
    evidence = xlsx_provenance.require_as_of(sample_workbook_spec)
    assert evidence["status"] == "pass"
    assert evidence["rejected_sources"] == []


def test_as_of_rejects_source_published_after_cutoff(sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["source_register"][0]["publication_date"] = "2026-08-01"
    with pytest.raises(GateError, match="as-of"):
        xlsx_provenance.require_as_of(spec)
    evidence = xlsx_provenance.as_of_evidence(spec)
    assert evidence["status"] == "fail"
    assert evidence["rejected_sources"] == ["src-10k-2025"]


def test_historical_build_requires_a_cutoff(sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    del spec["as_of_cutoff"]
    with pytest.raises(GateError):
        xlsx_provenance.require_as_of(spec)


def test_missing_publication_date_fails(sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    del spec["source_register"][0]["publication_date"]
    evidence = xlsx_provenance.as_of_evidence(spec)
    assert evidence["status"] == "fail"
    assert any("publication_date" in finding for finding in evidence["findings"])


def test_three_origins(sample_workbook_spec):
    assert xlsx_provenance.origin_of(sample_workbook_spec, "Model!$B$3") == "formula"
    assert xlsx_provenance.origin_of(sample_workbook_spec, "Inputs!$B$2") == "extraction"
    assert xlsx_provenance.origin_of(sample_workbook_spec, "Inputs!$B$3") == "assumption"
    assert xlsx_provenance.origin_of(sample_workbook_spec, "Inputs!$Z$9") == "unknown"


def test_assertion_text_for_each_origin(sample_workbook_spec):
    inputs = xlsx_provenance.input_index(sample_workbook_spec)
    assert "extraction from" in xlsx_provenance.assertion(inputs["Inputs!$B$2"])
    assert "assumption" in xlsx_provenance.assertion(inputs["Inputs!$B$3"])


def test_extraction_without_verification_fails_numeric_gate(sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    del spec["input_cells"][0]["verification"]
    with pytest.raises(GateError, match="numeric-provenance"):
        xlsx_provenance.require_numeric_provenance(spec)


def test_assumption_without_rationale_fails_numeric_gate(sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    del spec["input_cells"][1]["rationale"]
    with pytest.raises(GateError, match="numeric-provenance"):
        xlsx_provenance.require_numeric_provenance(spec)


def test_pasted_model_value_is_detected(sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    model = next(sheet for sheet in spec["sheets"] if sheet["name"] == "Model")
    model["rows"].append({"label": "Revenue projection FY2027E", "kind": "item", "values": [123.0]})
    hits = xlsx_provenance.find_pasted_model_values(spec)
    assert any("Revenue projection" in hit for hit in hits)


def test_lookahead_inputs(sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["source_register"][0]["as_of"] = "2026-09-30"
    leaks = xlsx_provenance.lookahead_inputs(spec)
    assert leaks and "src-10k-2025" in leaks[0]


def test_sources_gate_rejects_unknown_source(sample_workbook_spec):
    spec = copy.deepcopy(sample_workbook_spec)
    spec["input_cells"][0]["source_id"] = "ghost"
    with pytest.raises(GateError, match="source gate"):
        xlsx_provenance.require_sources(spec)
