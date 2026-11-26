"""Gate order, fail-closed semantics and manifest recording (FR-103–FR-105)."""
from __future__ import annotations

import pytest

from office import office_gates as gates
from office.paths import GateError

pytestmark = pytest.mark.office


def test_runner_stops_at_first_blocking_failure():
    calls: list[str] = []

    def ok(gate_id):
        def _run():
            calls.append(gate_id)
            return gates.GateResult(gate_id, gates.PASS, [], {})

        return _run

    runner = gates.GateRunner(("as-of", "structure", "numeric-provenance", "manifest"))
    results = runner.run_sequence(
        {
            "as-of": ok("as-of"),
            "structure": lambda: gates.GateResult("structure", gates.FAIL, ["bad"], {}),
            "numeric-provenance": ok("numeric-provenance"),
            "manifest": ok("manifest"),
        }
    )
    assert calls == ["as-of"]
    assert [result.id for result in results] == ["as-of", "structure"]
    assert runner.blocking_failure().id == "structure"


def test_missing_evaluator_fails_closed():
    runner = gates.GateRunner(("as-of",))
    result = runner.run("as-of")
    assert result.status == gates.FAIL
    assert "no evaluator" in result.findings[0]


def test_raising_evaluator_fails_closed():
    runner = gates.GateRunner(("structure",))

    def boom():
        raise RuntimeError("no file")

    result = runner.run("structure", boom)
    assert result.status == gates.FAIL
    assert "raised" in result.findings[0]


def test_not_run_is_never_a_pass():
    result = gates.gate_formula_error({"status": "not_run", "total_errors": 0})
    assert result.status == gates.FAIL
    assert result.blocking


def test_advisory_failure_does_not_stop_the_sequence():
    runner = gates.GateRunner(("review-markup", "manifest"))
    runner.run_sequence(
        {
            "review-markup": lambda: gates.gate_review_markup(
                {"shape_markups": [{"id": "m1", "applied": True, "confirmed": False}]}
            ),
            "manifest": lambda: gates.gate_manifest({"gates": []}),
        }
    )
    assert runner.summary() == {"review-markup": "warn", "manifest": "pass"}


def test_manifest_records_gate_results():
    runner = gates.GateRunner(("as-of",))
    runner.run("as-of", lambda: gates.gate_as_of({"as_of_cutoff": "2026-06-30", "as_of_date": "2026-06-30", "source_register": []}))
    records = runner.to_manifest()
    assert records == [{"id": "as-of", "status": "pass", "findings": []}]


def test_as_of_rejects_post_cutoff_source():
    spec = {
        "as_of_date": "2026-06-30",
        "as_of_cutoff": "2026-06-30",
        "source_register": [
            {"id": "ok", "publication_date": "2026-03-01", "as_of": "2025-12-31"},
            {"id": "future", "publication_date": "2026-08-01", "as_of": "2026-06-30"},
        ],
    }
    result = gates.gate_as_of(spec)
    assert result.status == gates.FAIL
    assert result.evidence["rejected_sources"] == ["future"]
    assert any("future" in finding for finding in result.findings)


def test_as_of_requires_cutoff_for_historical_build():
    result = gates.gate_as_of({"as_of_date": "2026-06-30", "source_register": []})
    assert result.status == gates.FAIL


def test_numeric_provenance_flags_pasted_model_value():
    spec = {
        "input_cells": [
            {"cell_ref": "Model!B2", "origin": None, "value": 100},
        ],
        "formula_cells": [],
    }
    result = gates.gate_numeric_provenance(spec)
    assert result.status == gates.FAIL
    assert any("no origin" in finding for finding in result.findings)
    assert any("no formula cells" in finding for finding in result.findings)


def test_numeric_provenance_requires_verification_for_extraction():
    spec = {
        "input_cells": [
            {"cell_ref": "Inputs!B2", "origin": "extraction", "value": 1, "source_id": "s1"},
        ],
        "formula_cells": [{"cell_ref": "Model!B2", "formula": "=Inputs!B2", "category": "projection"}],
    }
    result = gates.gate_numeric_provenance(spec)
    assert any("without verification" in finding for finding in result.findings)


def test_hardcode_rejects_literal_projection():
    spec = {
        "sheets": [
            {
                "name": "Model",
                "role": "statement",
                "rows": [{"label": "Revenue projection", "kind": "item", "values": [100.0]}],
            }
        ],
        "formula_cells": [],
        "input_cells": [],
    }
    result = gates.gate_hardcode(spec)
    assert result.status == gates.FAIL
    assert any("literal in a calculated area" in finding for finding in result.findings)


def test_checks_tie_fails_on_false_critical():
    recalc = {
        "status": "success",
        "total_errors": 0,
        "not_computed": [],
        "checks_status": "FAIL",
        "checks": [{"id": "bs", "passed": False, "severity": "critical"}],
    }
    result = gates.gate_checks_tie(recalc)
    assert result.status == gates.FAIL
    assert any("bs" in finding for finding in result.findings)


def test_deck_argument_rejects_label_title_and_missing_notes():
    from office import pptx_check

    slides = [
        {"index": 1, "title": "Cover", "texts": [], "notes": "Talk", "tables": 0, "charts": 0, "pictures": 0, "footer": ""},
        {"index": 2, "title": "Revenue", "texts": ["Revenue"], "notes": "", "tables": 1, "charts": 0, "pictures": 0, "footer": "Source: model"},
    ]
    findings = " ".join(pptx_check.argument_issues(slides))
    assert "label title" in findings
    assert "speaker notes" in findings


def test_require_pass_raises_gate_error():
    runner = gates.GateRunner(("as-of",))
    runner.run("as-of", lambda: gates.GateResult("as-of", gates.FAIL, ["leak"], {}))
    with pytest.raises(GateError):
        runner.require_pass()
