"""As-of and numeric-provenance enforcement (FR-009, FR-058, FR-099)."""
from __future__ import annotations

from typing import Mapping

from .office_gates import GateResult, gate_as_of, gate_numeric_provenance, gate_source
from .paths import GateError

PROJECTION_TOKENS = ("projection", "forecast", "estimate", "budget", "plan")


def as_of_evidence(spec: Mapping) -> dict:
    """Run the as-of gate and return the manifest-shaped evidence."""
    result = gate_as_of(spec)
    return {
        "status": "pass" if result.status == "pass" else "fail",
        "rejected_sources": result.evidence.get("rejected_sources", []),
        "findings": result.findings,
    }


def as_of_gate_record(spec: Mapping) -> dict:
    """The manifest-shaped subset of the as-of evidence."""
    evidence = as_of_evidence(spec)
    return {"status": evidence["status"], "rejected_sources": evidence["rejected_sources"]}


def require_as_of(spec: Mapping) -> dict:
    result = gate_as_of(spec)
    if result.status != "pass":
        raise GateError("as-of gate failed: " + "; ".join(result.findings))
    return as_of_evidence(spec)


def require_numeric_provenance(spec: Mapping) -> dict:
    result = gate_numeric_provenance(spec)
    if result.status != "pass":
        raise GateError("numeric-provenance gate failed: " + "; ".join(result.findings))
    return {"status": "pass", "inputs": result.evidence.get("inputs", 0), "formulas": result.evidence.get("formulas", 0)}


def require_sources(spec: Mapping) -> GateResult:
    result = gate_source(spec)
    if result.status != "pass":
        raise GateError("source gate failed: " + "; ".join(result.findings))
    return result


def source_index(spec: Mapping) -> dict[str, dict]:
    return {source["id"]: source for source in spec.get("source_register") or []}


def input_index(spec: Mapping) -> dict[str, dict]:
    return {cell["cell_ref"]: cell for cell in spec.get("input_cells") or []}


def origin_of(spec: Mapping, cell_ref: str) -> str:
    """Return the declared origin of a cell: formula | extraction | assumption | unknown."""
    for cell in spec.get("formula_cells") or []:
        if cell.get("cell_ref") == cell_ref:
            return "formula"
    cell = input_index(spec).get(cell_ref)
    if cell is None:
        return "unknown"
    return cell.get("origin", "unknown")


def assertion(cell: Mapping) -> str:
    """A one-line, human-readable provenance statement for a cell or figure."""
    label = cell.get("label", cell.get("cell_ref", "cell"))
    origin = cell.get("origin")
    if origin == "assumption":
        return f"{label}: assumption — {cell.get('rationale', 'no rationale')}"
    if origin == "extraction":
        verification = cell.get("verification") or {}
        return (
            f"{label}: extraction from {verification.get('source', cell.get('source_id', 'unknown'))}"
            f" ({verification.get('page_or_cell', 'n/a')}), verified by "
            f"{verification.get('extractor', 'unknown')}"
        )
    return f"{label}: no declared origin"


def is_forecast_row(row: Mapping) -> bool:
    label = str(row.get("label", "")).lower()
    return any(token in label for token in PROJECTION_TOKENS)


def find_pasted_model_values(spec: Mapping) -> list[str]:
    """Numeric literals inside a projection/forecast row are pasted model values."""
    hits: list[str] = []
    for sheet in spec.get("sheets") or []:
        if sheet.get("role") not in {"statement", "schedule", "calculation", "dashboard"}:
            continue
        for row in sheet.get("rows") or []:
            if not is_forecast_row(row):
                continue
            values = [value for value in (row.get("values") or []) if isinstance(value, (int, float))]
            if values and not row.get("formula"):
                hits.append(f"{sheet.get('name')}!{row.get('label')}")
    return hits


def lookahead_inputs(spec: Mapping) -> list[str]:
    """Inputs whose source or as-of date is after the build cutoff."""
    cutoff = spec.get("as_of_cutoff")
    if not cutoff:
        return []
    sources = source_index(spec)
    leaks = []
    for cell in spec.get("input_cells") or []:
        source = sources.get(cell.get("source_id", ""))
        if not source:
            continue
        for field in ("publication_date", "as_of"):
            value = source.get(field)
            if value and str(value) > str(cutoff):
                leaks.append(f"{cell.get('cell_ref')} via {source.get('id')} ({field} {value})")
    return leaks
