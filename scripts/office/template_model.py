"""Versioned workbook model-template contracts (FR-030/FR-037, SC-021).

The template YAML is the authoritative source of the core calculation arc. A
workbook spec supplies labels, input values and extensions; the template supplies
the formula cells, checks and named ranges that make the model a recognised kind.
Missing template cells are injected into the spec before the workbook is written;
a contract version that disagrees with the registry is refused.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

import yaml

from .paths import GateError, UsageError, kit_root

MODEL_TEMPLATE_DIR = "templates/office/models"
MODEL_TEMPLATE_FILES = {
    "3-statement": "3-statement.yaml",
    "dcf": "dcf.yaml",
    "comps": "comps.yaml",
    "lbo": "lbo.yaml",
    "sotp": "sotp.yaml",
    "value-bridge": "value-bridge.yaml",
    "statement-export": "statement-export.yaml",
    "scenario-sensitivity": "scenario-sensitivity.yaml",
}
TEMPLATE_ID_FILES = {
    "vertical-industry-peer": "vertical-industry-peer.yaml",
    "vertical-bi-kpi": "vertical-bi-kpi.yaml",
    "vertical-bio-pharm-catalyst": "vertical-bio-pharm-catalyst.yaml",
}


def contract_path(model_kind: str) -> Path:
    filename = MODEL_TEMPLATE_FILES.get(model_kind)
    if not filename:
        raise UsageError(f"no model-template contract for kind: {model_kind}")
    return kit_root() / MODEL_TEMPLATE_DIR / filename


def contract_path_for(template_id: str, model_kind: str) -> Path:
    filename = TEMPLATE_ID_FILES.get(template_id)
    if filename:
        return kit_root() / MODEL_TEMPLATE_DIR / filename
    return contract_path(model_kind)


def load_contract(model_kind: str, template_id: str | None = None) -> dict:
    path = contract_path_for(template_id, model_kind) if template_id else contract_path(model_kind)
    if not path.is_file():
        raise GateError(f"model template contract missing: {path.name}")
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise GateError(f"model template contract is not valid YAML: {path.name}: {exc}") from exc
    if not document.get("id") or not document.get("version"):
        raise GateError(f"model template contract missing id/version: {path.name}")
    return document


def canonical_ref(ref: str) -> str:
    """Canonicalize a sheet/cell reference for comparisons.

    Strips `$`, surrounding single quotes and sheet-case differences so
    `'Bridge'!$B$2`, `Bridge!B2` and `bridge!$b$2` compare equal.
    """
    text = str(ref).replace("$", "").strip()
    if "!" in text:
        sheet, cell = text.split("!", 1)
        return f"{sheet.strip().strip(chr(39)).lower()}!{cell.upper()}"
    return text.lower()


def _ref_key(ref: str) -> str:
    return canonical_ref(ref)


def apply_contract(spec: Mapping, template_entry) -> dict:
    """Return a merged spec whose core formulas/checks/names include the template."""
    merged = {
        **spec,
        "formula_cells": [dict(item) for item in spec.get("formula_cells") or []],
        "checks": [dict(item) for item in spec.get("checks") or []],
        "named_ranges": dict(spec.get("named_ranges") or {}),
    }
    contract = load_contract(str(spec.get("model_kind") or ""), str(template_entry.id))
    if str(contract["id"]) != str(template_entry.id):
        raise GateError(
            f"template contract id mismatch: contract {contract['id']} vs registry {template_entry.id}"
        )
    if str(contract["version"]) != str(template_entry.version):
        raise GateError(
            "template contract version mismatch: "
            f"contract {contract['version']} vs registry {template_entry.version}; bump the template version"
        )

    spec_sheets = {sheet.get("name") for sheet in spec.get("sheets") or []}

    def _sheet_of(ref: str) -> str:
        return str(ref).split("!", 1)[0].strip("'") if "!" in str(ref) else ""

    formula_keys = {_ref_key(item["cell_ref"]): item for item in merged["formula_cells"]}
    injected = 0
    skipped = []
    for item in contract.get("core_formula_cells") or []:
        key = _ref_key(item.get("cell_ref", ""))
        if not key:
            continue
        if _sheet_of(item.get("cell_ref", "")) not in spec_sheets:
            skipped.append(item.get("cell_ref"))
            continue
        if key not in formula_keys:
            merged["formula_cells"].append(dict(item))
            formula_keys[key] = dict(item)
            injected += 1
        elif str(formula_keys[key].get("formula")) != str(item.get("formula")):
            # A spec may extend or intentionally diverge; the divergence is
            # recorded as an override, never silently replacing a core formula.
            overrides = merged.get("template_overrides") or []
            declared = any(
                _ref_key(entry.get("cell_ref", "")) == key
                and str(entry.get("template_version")) == str(contract["version"])
                and entry.get("reason")
                for entry in overrides
            )
            if not declared:
                raise GateError(
                    f"template formula override at {item['cell_ref']} needs template_version="
                    f"{contract['version']} and a reason"
                )

    check_ids = {item.get("id") for item in merged["checks"]}
    skipped_checks = []
    for item in contract.get("core_checks") or []:
        if any(
            _sheet_of(ref) not in spec_sheets
            for ref in _formula_sheets(item.get("formula", ""))
        ):
            skipped_checks.append(item.get("id"))
        if item.get("id") not in check_ids:
            # A core check is always injected. If it references a missing sheet,
            # the checks-tie gate fails at recalc; it is never silently dropped.
            merged["checks"].append(dict(item))
            check_ids.add(item.get("id"))

    missing_sheets = [
        reference
        for reference in (contract.get("core_named_ranges") or {}).values()
        if _sheet_of(reference) not in spec_sheets
    ]
    overrides = merged.get("template_overrides") or []
    for name, reference in (contract.get("core_named_ranges") or {}).items():
        if name in merged["named_ranges"] and canonical_ref(
            merged["named_ranges"][name]
        ) != canonical_ref(reference):
            declared = any(
                str(entry.get("name")) == name
                and str(entry.get("template_version")) == str(contract["version"])
                and entry.get("reason")
                for entry in overrides
            )
            if not declared:
                raise GateError(
                    f"template named-range override at {name} needs template_version="
                    f"{contract['version']} and a reason"
                )
        merged["named_ranges"].setdefault(name, reference)

    charts = merged.setdefault("charts", [])
    chart_ids = {str(chart.get("id")) for chart in charts}
    injected_charts = 0
    skipped_charts: list[str] = []
    for item in contract.get("core_charts") or []:
        refs = [item.get("data_range"), item.get("categories")]
        refs += [series.get("range") for series in item.get("series") or []]
        if any(
            _sheet_of(reference) and _sheet_of(reference) not in spec_sheets
            for reference in refs
            if reference
        ):
            skipped_charts.append(str(item.get("id")))
            continue
        if str(item.get("id")) not in chart_ids:
            charts.append(dict(item))
            chart_ids.add(str(item.get("id")))
            injected_charts += 1

    merged["template_ingested"] = True
    merged["template_contract_version"] = contract["version"]
    merged["template_injected_formulas"] = injected
    merged["template_skipped_formulas"] = skipped
    merged["template_skipped_checks"] = skipped_checks
    merged["template_skipped_named_ranges"] = missing_sheets
    merged["template_injected_charts"] = injected_charts
    merged["template_skipped_charts"] = skipped_charts
    return merged


def _formula_sheets(formula: str) -> set[str]:
    import re

    sheets = set()
    for match in re.finditer(r"(?:'([^']+)'|([A-Za-z_][A-Za-z0-9_ ]*))!", str(formula)):
        sheets.add((match.group(1) or match.group(2)).strip())
    return sheets
