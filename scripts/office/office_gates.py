"""Ordered, fail-closed Office gates (spec 073 FR-103–FR-105, contract office-gates.md)."""
from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from .paths import GateError

PASS = "pass"
WARN = "warn"
FAIL = "fail"
NOT_RUN = "not_run"

BLOCKING = {
    "office-compat",
    "as-of",
    "numeric-provenance",
    "formula-error",
    "hardcode",
    "checks-tie",
    "chart",
    "source",
    "structure",
    "template",
    "deck-argument",
    "number-consistency",
    "visual-render",
    "design-conformance",
    "traceability",
    "manifest",
    "preservation",
    "edit-checkpoint",
    "cost-regression",
}

ADVISORY = {"review-markup", "benchmark"}

WORKBOOK_BUILD = (
    "as-of",
    "structure",
    "numeric-provenance",
    "formula-error",
    "hardcode",
    "checks-tie",
    "chart",
    "source",
    "template",
    "manifest",
    "office-compat",
)

WORKBOOK_EDIT = (
    "edit-checkpoint",
    "preservation",
    "numeric-provenance",
    "formula-error",
    "hardcode",
    "checks-tie",
    "chart",
    "source",
    "template",
    "manifest",
    "office-compat",
)

DECK_BUILD = (
    "structure",
    "deck-argument",
    "source",
    "template",
    "design-conformance",
    "visual-render",
    "number-consistency",
    "traceability",
    "manifest",
    "office-compat",
)

DECK_REFRESH = (
    "manifest",
    "number-consistency",
    "traceability",
    "design-conformance",
    "visual-render",
    "manifest",
)


@dataclass
class GateResult:
    id: str
    status: str
    findings: list[str]
    evidence: dict[str, Any]

    def to_manifest(self) -> dict:
        # The manifest schema allows only id/status/findings on a gate record.
        return {"id": self.id, "status": self.status, "findings": list(self.findings)}

    @property
    def blocking(self) -> bool:
        return self.id in BLOCKING

    @property
    def failed(self) -> bool:
        return self.status == FAIL


def _result(gate_id: str, findings: Sequence[str], evidence: Mapping | None = None, *, warn_only: bool = False) -> GateResult:
    findings = list(findings)
    status = FAIL if findings and not warn_only else (WARN if findings else PASS)
    return GateResult(gate_id, status, findings, dict(evidence or {}))


def _unknown(gate_id: str, reason: str) -> GateResult:
    # A gate that cannot evaluate its input fails closed.
    return GateResult(gate_id, FAIL, [f"{gate_id}: {reason}"], {})


# --------------------------------------------------------------------------
# Workbook gates


def gate_structure(path: str | Path, expected_kind: str = "xlsx") -> GateResult:
    """ZIP/package sanity for either artifact type."""
    path = Path(path)
    if not path.is_file():
        return _unknown("structure", f"artifact missing: {path.name}")
    try:
        with zipfile.ZipFile(path) as archive:
            bad = archive.testzip()
            if bad:
                return _unknown("structure", f"corrupt member: {bad}")
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return _unknown("structure", "not a valid OOXML ZIP package")
    if expected_kind == "xlsx":
        required = {"[Content_Types].xml", "xl/workbook.xml"}
    else:
        required = {"[Content_Types].xml", "ppt/presentation.xml"}
    missing = sorted(required - names)
    return _result("structure", [f"structure: missing {name}" for name in missing], {"members": len(names)})


def gate_office_compat(path: str | Path, expected_kind: str = "xlsx") -> GateResult:
    path = Path(path)
    structure = gate_structure(path, expected_kind)
    if structure.status == FAIL:
        return GateResult("office-compat", FAIL, structure.findings, structure.evidence)
    try:
        with zipfile.ZipFile(path) as archive:
            content_types = archive.read("[Content_Types].xml").decode("utf-8", "replace")
    except KeyError:
        return _unknown("office-compat", "missing [Content_Types].xml")
    findings = []
    if "Override" not in content_types and "Default" not in content_types:
        findings.append("office-compat: content types declare no parts")
    return _result("office-compat", findings, {"size_bytes": path.stat().st_size})


def gate_as_of(spec: Mapping, *, historical: bool = True) -> GateResult:
    findings: list[str] = []
    rejected: list[str] = []
    cutoff = spec.get("as_of_cutoff")
    if historical and not cutoff:
        return _unknown("as-of", "historical build requires as_of_cutoff")
    if cutoff and spec.get("as_of_date") and str(spec["as_of_date"]) > str(cutoff):
        findings.append(f"as-of: as_of_date {spec['as_of_date']} is after the cutoff {cutoff}")
    for source in spec.get("source_register") or []:
        published = source.get("publication_date")
        amount = source.get("as_of")
        if not published:
            findings.append(f"as-of: source {source.get('id')} has no publication_date")
            continue
        if cutoff and str(published) > str(cutoff):
            findings.append(f"as-of: source {source.get('id')} published {published} after cutoff {cutoff}")
            rejected.append(str(source.get("id")))
        if amount and cutoff and str(amount) > str(cutoff):
            findings.append(f"as-of: source {source.get('id')} as_of {amount} after cutoff {cutoff}")
            rejected.append(str(source.get("id")))
    return _result("as-of", findings, {"cutoff": cutoff, "rejected_sources": rejected})


FORMULA_CATEGORIES = {
    "projection",
    "margin",
    "discount_factor",
    "pv",
    "terminal_value",
    "sensitivity",
    "subtotal",
    "ratio",
    "comp_multiple",
}


def gate_numeric_provenance(spec: Mapping) -> GateResult:
    findings: list[str] = []
    inputs = spec.get("input_cells") or []
    formulas = spec.get("formula_cells") or []
    input_refs = {cell.get("cell_ref") for cell in inputs}
    formula_refs = {cell.get("cell_ref") for cell in formulas}
    overlap = sorted(ref for ref in input_refs & formula_refs if ref)
    for ref in overlap:
        findings.append(f"numeric-provenance: {ref} is declared as both input and formula")
    for cell in inputs:
        origin = cell.get("origin")
        if origin == "extraction":
            if not cell.get("verification"):
                findings.append(f"numeric-provenance: {cell.get('cell_ref')} extracted without verification")
            if not cell.get("source_id"):
                findings.append(f"numeric-provenance: {cell.get('cell_ref')} extracted without source_id")
        elif origin == "assumption":
            if not cell.get("rationale"):
                findings.append(f"numeric-provenance: {cell.get('cell_ref')} assumption without rationale")
        else:
            findings.append(f"numeric-provenance: {cell.get('cell_ref')} has no origin")
        if cell.get("value") is None and cell.get("origin") != "assumption":
            findings.append(f"numeric-provenance: {cell.get('cell_ref')} has no value")
    for cell in formulas:
        formula = cell.get("formula", "")
        category = cell.get("category")
        if category in FORMULA_CATEGORIES and not str(formula).startswith("="):
            findings.append(f"numeric-provenance: {cell.get('cell_ref')} {category} is not a formula")
    if not formulas:
        findings.append("numeric-provenance: workbook declares no formula cells")
    return _result("numeric-provenance", findings, {"inputs": len(inputs), "formulas": len(formulas)})


def gate_hardcode(spec: Mapping) -> GateResult:
    findings: list[str] = []
    formula_rows = {(cell.get("cell_ref") or "").split("!")[0] for cell in spec.get("formula_cells") or []}
    for sheet in spec.get("sheets") or []:
        role = sheet.get("role")
        if role not in {"statement", "schedule", "calculation", "dashboard"}:
            continue
        for row in sheet.get("rows") or []:
            values = row.get("values") or []
            if not values or row.get("formula"):
                continue
            label = (row.get("label") or "").lower()
            if any(token in label for token in ("projection", "forecast", "margin", "pv", "terminal", "sensitivity", "fv", "discount")):
                findings.append(
                    f"hardcode: {sheet.get('name')} row '{row.get('label')}' is a literal in a calculated area"
                )
    for cell in spec.get("input_cells") or []:
        sheet = (cell.get("cell_ref") or "").split("!")[0].strip("'")
        roles = {s.get("name"): s.get("role") for s in spec.get("sheets") or []}
        if roles.get(sheet) not in {"inputs", "cover", "sources", "audit", "checks"}:
            findings.append(f"hardcode: input {cell.get('cell_ref')} is not on an Inputs sheet")
    return _result("hardcode", findings, {"forms_with_rows": len(formula_rows)})


def gate_formula_error(recalc: Mapping | None) -> GateResult:
    if not recalc:
        return _unknown("formula-error", "no recalc result")
    status = recalc.get("status")
    if status in {"not_run", "unavailable"}:
        return GateResult("formula-error", FAIL, [f"formula-error: recalc {status}"], dict(recalc))
    errors = int(recalc.get("total_errors", 0))
    findings = []
    if errors:
        findings.append(f"formula-error: {errors} live errors after recalc")
    for ref in recalc.get("not_computed") or []:
        findings.append(f"formula-error: {ref} not computed")
    return _result("formula-error", findings, dict(recalc))


def gate_checks_tie(recalc: Mapping | None) -> GateResult:
    if not recalc:
        return _unknown("checks-tie", "no recalc result")
    checks = recalc.get("checks")
    if checks is None:
        return _unknown("checks-tie", "no Checks results in recalc")
    findings = []
    critical_failed = 0
    for check in checks:
        passed = bool(check.get("passed"))
        if not passed:
            findings.append(f"checks-tie: {check.get('id')} is FALSE")
            if check.get("severity") == "critical":
                critical_failed += 1
    overall = recalc.get("checks_status")
    if overall is not None and str(overall).upper() != "PASS":
        findings.append(f"checks-tie: overall status is {overall}")
    return _result("checks-tie", findings, {"checks": len(checks), "critical_failed": critical_failed})


def gate_chart(charts: Sequence[Mapping], chart_report: Mapping | None = None) -> GateResult:
    findings: list[str] = []
    for chart in charts or []:
        cid = chart.get("id") or chart.get("title") or "chart"
        for field in ("title", "source"):
            if not chart.get(field):
                findings.append(f"chart: {cid} has no {field}")
        if not chart.get("data_range"):
            findings.append(f"chart: {cid} has no bound data range")
        flags = chart.get("flags") or {}
        if flags.get("rounded_corners") is True:
            findings.append(f"chart: {cid} rounds corners")
        if flags.get("legend_overlay") is True:
            findings.append(f"chart: {cid} overlays the legend")
        if flags.get("axis_delete") is True:
            findings.append(f"chart: {cid} deletes an axis")
    if chart_report:
        for issue in chart_report.get("issues") or []:
            findings.append(f"chart: {issue}")
    return _result("chart", findings, {"charts": len(charts or [])})


def gate_source(spec: Mapping, bindings: Iterable[Mapping] | None = None) -> GateResult:
    findings: list[str] = []
    register = {source.get("id") for source in spec.get("source_register") or []}
    for cell in spec.get("input_cells") or []:
        classification = cell.get("classification")
        if classification in {"historical", "market_data", "derived"} and not cell.get("source_id"):
            findings.append(f"source: {cell.get('cell_ref')} has no source_id")
        if cell.get("source_id") and cell["source_id"] not in register:
            findings.append(f"source: {cell.get('cell_ref')} cites unknown source {cell['source_id']}")
    for binding in bindings or []:
        if not binding.get("model_ref") and not binding.get("citation"):
            findings.append(f"source: binding {binding.get('figure_id')} has no model_ref or citation")
    return _result("source", findings, {"sources": len(register)})


def gate_template(template_entry: Mapping | None, spec: Mapping | None = None) -> GateResult:
    if not template_entry:
        return _unknown("template", "template is not registered")
    findings = []
    if template_entry.get("status") not in (None, "active"):
        findings.append(f"template: status is {template_entry.get('status')}")
    if not template_entry.get("tokens_version"):
        findings.append("template: no token version")
    if spec is not None:
        notes = spec.get("construction_notes") or []
        if not notes:
            findings.append("template: workbook has no construction notes")
        if spec.get("construction_notes_status") == "not_supplied":
            findings.append("template: construction notes are not supplied (warning)")
    return _result("template", findings, {"id": template_entry.get("id")})


# --------------------------------------------------------------------------
# Deck gates


def gate_deck_argument(spec: Mapping) -> GateResult:
    findings = []
    slides = spec.get("slides") or []
    if not slides:
        return _unknown("deck-argument", "deck has no slides")
    content_slides = [slide for slide in slides if slide.get("kind") == "content"]
    if not content_slides:
        findings.append("deck-argument: no content slides")
    for slide in slides:
        sid = slide.get("id") or "<unknown>"
        title = slide.get("action_title") or ""
        if slide.get("kind") == "content":
            if not slide.get("action_title"):
                findings.append(f"deck-argument: slide {sid} has no action title")
            elif len(title.split()) > 20:
                findings.append(f"deck-argument: slide {sid} action title exceeds 20 words")
            if not slide.get("exhibit") and not slide.get("body"):
                findings.append(f"deck-argument: slide {sid} has no exhibit")
            notes = slide.get("notes") or {}
            if not notes.get("trace_refs"):
                findings.append(f"deck-argument: slide {sid} has no trace in speaker notes")
    if slides[-1].get("kind") not in {"disclaimer", "appendix"}:
        findings.append("deck-argument: last slide is not the disclaimer")
    return _result("deck-argument", findings, {"slides": len(slides), "content": len(content_slides)})


def gate_number_consistency(report: Mapping | None) -> GateResult:
    if not report:
        return _unknown("number-consistency", "no number-consistency report")
    findings = [f"number-consistency: {issue}" for issue in report.get("issues") or []]
    return _result("number-consistency", findings, {"checked": report.get("checked", 0)})


def gate_visual_render(report: Mapping | None) -> GateResult:
    if not report:
        return _unknown("visual-render", "no render result")
    if report.get("status") in {"not_run", "failed"}:
        return GateResult("visual-render", FAIL, [f"visual-render: {report.get('status')}"], dict(report))
    findings = [f"visual-render: {issue}" for issue in report.get("issues") or []]
    return _result("visual-render", findings, {"slides": report.get("slides", 0)})


def gate_design_conformance(report: Mapping | None) -> GateResult:
    if not report:
        return _unknown("design-conformance", "no design report")
    findings = [f"design-conformance: {issue}" for issue in report.get("issues") or []]
    return _result("design-conformance", findings, {"checked": report.get("checked", 0)})


def gate_traceability(report: Mapping | None) -> GateResult:
    if not report:
        return _unknown("traceability", "no trace report")
    findings = [f"traceability: {issue}" for issue in report.get("issues") or []]
    return _result("traceability", findings, {"bindings": report.get("bindings", 0)})


def gate_manifest(manifest: Mapping | None, verification: Mapping | None = None) -> GateResult:
    if not manifest:
        return _unknown("manifest", "no manifest")
    findings = []
    if verification:
        for stale in verification.get("stale") or []:
            findings.append(f"manifest: stale {stale}")
        for error in verification.get("errors") or []:
            findings.append(f"manifest: {error}")
    for gate in manifest.get("gates") or []:
        if gate.get("status") == "fail" and gate.get("id") in BLOCKING:
            findings.append(f"manifest: blocking gate {gate.get('id')} failed")
    return _result("manifest", findings)


def gate_preservation(receipt: Mapping | None) -> GateResult:
    if not receipt:
        return _unknown("preservation", "no preservation receipt")
    findings = []
    if not receipt.get("reopen_ok", False):
        findings.append("preservation: edited workbook failed to reopen")
    for dropped in receipt.get("dropped") or []:
        if not dropped.get("approved"):
            findings.append(f"preservation: dropped {dropped.get('feature')} was not approved")
    return _result("preservation", findings, dict(receipt))


def gate_edit_checkpoint(edit: Mapping | None) -> GateResult:
    if not edit:
        return _unknown("edit-checkpoint", "no edit classification")
    findings = []
    kind = edit.get("kind")
    if kind in {"multi_cell", "formula", "scenario"}:
        if not edit.get("plan"):
            findings.append("edit-checkpoint: multi-cell/formula/scenario edit has no plan")
        if not edit.get("approved"):
            findings.append("edit-checkpoint: edit applied without approval")
    if kind == "single_cell" and not edit.get("old_new"):
        findings.append("edit-checkpoint: single-cell correction does not report old/new")
    return _result("edit-checkpoint", findings, {"kind": kind})


def gate_review_markup(report: Mapping | None) -> GateResult:
    if not report:
        return GateResult("review-markup", NOT_RUN, ["review-markup: no review report"], {})
    findings = []
    for markup in report.get("shape_markups") or []:
        if markup.get("applied") and not markup.get("confirmed"):
            findings.append(f"review-markup: shape markup {markup.get('id')} applied without confirmation")
    return _result("review-markup", findings, {"shape_markups": len(report.get("shape_markups") or [])}, warn_only=True)


def gate_cost_regression(metrics: Mapping | None) -> GateResult:
    if not metrics:
        return _unknown("cost-regression", "no benchmark metrics")
    regression = metrics.get("regression") or {}
    status = regression.get("status")
    if status == "no_baseline":
        return GateResult("cost-regression", WARN, ["cost-regression: no baseline; first run"], {})
    findings = [f"cost-regression: {reason}" for reason in regression.get("reasons") or []]
    return _result("cost-regression", findings, {"status": status})


# --------------------------------------------------------------------------
# Runner


class GateRunner:
    """Execute a declared gate sequence, fail-closed and with recorded evidence."""

    def __init__(self, sequence: Sequence[str]):
        self.sequence = tuple(sequence)
        self.results: list[GateResult] = []

    def run(self, gate_id: str, evaluator: Callable[[], GateResult] | None = None) -> GateResult:
        if evaluator is None:
            result = _unknown(gate_id, "no evaluator supplied")
        else:
            try:
                result = evaluator()
            except Exception as exc:  # fail closed, never open
                result = _unknown(gate_id, f"gate raised {type(exc).__name__}: {exc}")
            if result.id != gate_id:
                result = _unknown(gate_id, f"evaluator returned gate {result.id}")
        self.results.append(result)
        return result

    def run_sequence(self, evaluators: Mapping[str, Callable[[], GateResult]]) -> list[GateResult]:
        for gate_id in self.sequence:
            result = self.run(gate_id, evaluators.get(gate_id))
            if result.status == FAIL and result.blocking:
                break
        return self.results

    def blocking_failure(self) -> GateResult | None:
        for result in self.results:
            if result.status == FAIL and result.blocking:
                return result
        return None

    def require_pass(self) -> None:
        failure = self.blocking_failure()
        if failure is not None:
            detail = "; ".join(failure.findings) or f"{failure.id} failed"
            raise GateError(f"blocking gate {failure.id} failed: {detail}")

    def to_manifest(self) -> list[dict]:
        return [result.to_manifest() for result in self.results]

    def summary(self) -> dict:
        return {
            result.id: result.status
            for result in self.results
        }
