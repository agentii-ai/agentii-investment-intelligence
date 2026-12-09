"""Auditable XLSX construction (FR-020–FR-039, FR-050–FR-062).

Every calculation cell is a live formula; every input declares an origin; the
workbook carries Cover, Inputs, Checks, Sources, Audit and construction notes.
A failed gate leaves no file at the delivery path.
"""
from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import jsonschema
import openpyxl
import yaml
from openpyxl.comments import Comment
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.workbook.defined_name import DefinedName

from . import KERNEL_VERSION, formula_survival, manifest as mf, model_values, office_gates as og, template_model, xlsx_audit, xlsx_cached, xlsx_charts, xlsx_format, xlsx_provenance
from .office_gates import GateResult, GateRunner
from .paths import GateError, UsageError, contracts_dir, kit_root, quarantine_dir
from .recalc_adapter import read_checks, recalc_report
from .template_registry import TemplateRegistry, registry_path

SPEC_SCHEMA = "workbook-spec.schema.json"
REQUIRED_ROLES = {"cover", "inputs", "checks", "sources", "audit"}


def _utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# --------------------------------------------------------------------------
# Spec loading


def _schema() -> dict:
    path = contracts_dir() / SPEC_SCHEMA
    if not path.is_file():
        raise UsageError(f"workbook schema not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_spec(path: str | Path) -> dict:
    path = Path(path)
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UsageError(f"{path.name}: invalid JSON: {exc}") from exc
    try:
        jsonschema.Draft202012Validator(_schema()).validate(spec)
    except jsonschema.ValidationError as exc:
        location = "/".join(str(part) for part in exc.absolute_path) or "<root>"
        raise UsageError(f"{path.name}: schema violation at {location}: {exc.message}") from exc
    validate_semantics(spec)
    return spec


def validate_semantics(spec: Mapping) -> None:
    names = [sheet.get("name") for sheet in spec.get("sheets") or []]
    if len(names) != len(set(names)):
        raise UsageError("sheet names are not unique")
    roles = {sheet.get("role") for sheet in spec.get("sheets") or []}
    missing = REQUIRED_ROLES - roles
    if missing:
        raise UsageError(f"workbook is missing required sheet roles: {sorted(missing)}")
    check_ids = [check.get("id") for check in spec.get("checks") or []]
    if len(check_ids) != len(set(check_ids)):
        raise UsageError("check ids are not unique")
    for cell in spec.get("formula_cells") or []:
        if cell.get("category") in xlsx_provenance.PROJECTION_TOKENS and not str(cell.get("formula", "")).startswith("="):
            raise UsageError(f"{cell.get('cell_ref')} is a projection without a formula")
    if spec.get("construction_notes_status") == "not_supplied":
        if not spec.get("construction_notes"):
            raise UsageError("construction_notes must record 'not supplied' explicitly")


# --------------------------------------------------------------------------
# Reference helpers


def parse_ref(ref: str) -> tuple[str, str]:
    if "!" not in ref:
        raise UsageError(f"cell reference is not sheet-qualified: {ref}")
    sheet, address = ref.rsplit("!", 1)
    return sheet.strip("'").replace("''", "'"), address.replace("$", "")


def _sheet_roles(spec: Mapping) -> dict[str, str]:
    return {sheet.get("name"): sheet.get("role") for sheet in spec.get("sheets") or []}


def _is_cross_sheet(formula: str, home: str, sheet_names: set[str]) -> bool:
    for name in sheet_names:
        if name != home and f"{name}!" in formula:
            return True
    return False


def _formula_role(formula: str, home: str, sheet_names: set[str]) -> str:
    if "[" in formula and "]" in formula:
        return "external"
    if _is_cross_sheet(formula, home, sheet_names):
        return "cross_sheet"
    return "formula"


def _unit_format(unit: str | None, formatting: Mapping | None) -> str:
    return xlsx_format.number_format(unit or "zero", formatting)


# --------------------------------------------------------------------------
# Population


def _ensure_sheets(workbook, spec: Mapping) -> dict[str, Any]:
    if "Sheet" in workbook.sheetnames and len(workbook.sheetnames) == 1:
        workbook.remove(workbook["Sheet"])
    sheets = {}
    for sheet_spec in spec["sheets"]:
        worksheet = workbook.create_sheet(title=sheet_spec["name"])
        xlsx_format.apply_sheet_conventions(worksheet, sheet_spec, spec.get("formatting"))
        sheets[sheet_spec["name"]] = worksheet
    return sheets


def _write_cover(worksheet, spec: Mapping, template_entry, warnings: list[str]) -> None:
    formatting = spec.get("formatting")
    rows = [
        ("Agentii model", spec["title"]),
        ("Ticker", spec["primary_ticker"]),
        ("As of", spec["as_of_date"]),
        ("As-of cutoff", spec.get("as_of_cutoff", "not declared")),
        ("Units", spec["units"]),
        ("Currency", spec.get("currency", "USD")),
        ("Model kind", spec["model_kind"]),
        ("Template", f"{template_entry.id}@{template_entry.version}"),
        ("Kernel", KERNEL_VERSION),
        ("Built", _utc()),
        ("Construction notes", spec.get("construction_notes_status", "supplied")),
        (
            "Compliance notice",
            "Editable model. Every calculation is a live formula; inputs are sourced or declared assumptions.",
        ),
    ]
    for index, (label, value) in enumerate(rows, start=1):
        key = worksheet.cell(row=index, column=1, value=label)
        xlsx_format.apply_row_label(key, kind="item", level=0, formatting=formatting)
        cell = worksheet.cell(row=index, column=2, value=xlsx_format.sanitize_cell_text(value))
        cell.font = xlsx_format.font_for("formula", formatting, bold=index <= 2)
    worksheet.column_dimensions["A"].width = 22
    worksheet.column_dimensions["B"].width = 90
    if spec.get("construction_notes_status") == "not_supplied":
        warning = "construction notes were not supplied; the model's rationale is unknown"
        warnings.append(warning)
        worksheet.cell(row=len(rows) + 2, column=1, value="Warning").font = xlsx_format.font_for(
            "warning", formatting, bold=True
        )
        worksheet.cell(row=len(rows) + 2, column=2, value=warning)


def _write_rows(worksheet, sheet_spec: Mapping, spec: Mapping) -> None:
    formatting = spec.get("formatting")
    roles = _sheet_roles(spec)
    sheet_names = set(roles)
    role = sheet_spec.get("role")
    for row_index, row in enumerate(sheet_spec.get("rows") or [], start=2):
        label = worksheet.cell(row=row_index, column=1, value=xlsx_format.sanitize_cell_text(row.get("label", "")))
        xlsx_format.apply_row_label(
            label, kind=row.get("kind", "item"), level=row.get("indent", row.get("level", 0)), formatting=formatting
        )
        values = list(row.get("values") or [])
        formula = row.get("formula")
        if formula:
            values = values or [None]
            for offset, _ in enumerate(values):
                column = 2 + offset
                rendered = formula
                if "{c}" in rendered:
                    rendered = rendered.replace("{c}", get_column_letter(column))
                cell = worksheet.cell(row=row_index, column=column, value=rendered)
                xlsx_format.apply_value_cell(
                    cell,
                    value_kind=row.get("format", "zero"),
                    role=_formula_role(rendered, sheet_spec["name"], sheet_names),
                    formatting=formatting,
                    kind=row.get("kind", "item"),
                )
        else:
            for offset, value in enumerate(values):
                column = 2 + offset
                if isinstance(value, str):
                    cell = worksheet.cell(row=row_index, column=column, value=xlsx_format.sanitize_cell_text(value))
                    xlsx_format.apply_value_cell(
                        cell,
                        value_kind="year" if value.isdigit() and len(value) == 4 else "zero",
                        role="input" if role == "inputs" else "formula",
                        formatting=formatting,
                        kind=row.get("kind", "item"),
                    )
                else:
                    cell = worksheet.cell(row=row_index, column=column, value=value)
                    xlsx_format.apply_value_cell(
                        cell,
                        value_kind=row.get("format", "zero"),
                        role="input" if role == "inputs" else "formula",
                        formatting=formatting,
                        kind=row.get("kind", "item"),
                    )
        if row.get("comment"):
            label.comment = Comment(str(row["comment"]), "Agentii")
        if row.get("source_id"):
            label.comment = Comment(f"Source: {row['source_id']}", "Agentii")


def _write_inputs(workbook, spec: Mapping, warnings: list[str]) -> None:
    formatting = spec.get("formatting")
    sources = xlsx_provenance.source_index(spec)
    for cell_spec in spec.get("input_cells") or []:
        sheet_name, address = parse_ref(cell_spec["cell_ref"])
        if sheet_name not in workbook.sheetnames:
            raise GateError(f"input references unknown sheet: {cell_spec['cell_ref']}")
        worksheet = workbook[sheet_name]
        cell = worksheet[address]
        cell.value = xlsx_format.sanitize_cell_text(cell_spec.get("value"))
        cell.font = xlsx_format.font_for("input", formatting)
        cell.number_format = cell_spec.get("format") or _unit_format(cell_spec.get("unit"), formatting)
        note = xlsx_provenance.assertion(cell_spec)
        source = sources.get(cell_spec.get("source_id", ""))
        if source:
            note += f"\nSource: {source.get('source')} ({source.get('classification')})"
            if source.get("citation_url"):
                note += f"\n{source['citation_url']}"
        cell.comment = Comment(note, "Agentii")
        if cell_spec.get("origin") == "assumption" and not cell_spec.get("rationale"):
            warnings.append(f"{cell_spec['cell_ref']}: assumption without a rationale")


def _write_formulas(workbook, spec: Mapping) -> None:
    formatting = spec.get("formatting")
    sheet_names = set(workbook.sheetnames)
    for cell_spec in spec.get("formula_cells") or []:
        sheet_name, address = parse_ref(cell_spec["cell_ref"])
        if sheet_name not in workbook.sheetnames:
            raise GateError(f"formula references unknown sheet: {cell_spec['cell_ref']}")
        worksheet = workbook[sheet_name]
        formula = cell_spec["formula"]
        cell = worksheet[address]
        cell.value = formula
        role = _formula_role(formula, sheet_name, sheet_names)
        cell.font = xlsx_format.font_for(role, formatting)
        cell.number_format = cell_spec.get("format") or _unit_format(None, formatting)
        category = cell_spec.get("category")
        note = f"category: {category}"
        if cell_spec.get("description"):
            note += f"\n{cell_spec['description']}"
        if cell_spec.get("source_id"):
            note += f"\nsource: {cell_spec['source_id']}"
        cell.comment = Comment(note, "Agentii")


def _valid_excel_name(name: str) -> bool:
    """Excel rejects a defined name that reads as a cell reference (e.g. `rev25`)."""
    import re

    match = re.fullmatch(r"([A-Za-z]{1,3})([0-9]+)", name)
    if not match:
        return True
    try:
        column = column_index_from_string(match.group(1).upper())
    except ValueError:
        return True
    return column > 16384  # beyond XFD: safe as a name


def _write_named_ranges(workbook, spec: Mapping) -> None:
    for name, reference in (spec.get("named_ranges") or {}).items():
        if not _valid_excel_name(name):
            raise GateError(f"named range {name!r} reads as a cell reference; rename it")
        try:
            workbook.defined_names.add(DefinedName(name, attr_text=reference))
        except (ValueError, TypeError) as exc:
            raise GateError(f"invalid named range {name}={reference}: {exc}") from exc


def _write_checks(workbook, spec: Mapping) -> None:
    formatting = spec.get("formatting")
    worksheet = workbook["Checks"]
    headers = ["ID", "Check", "Expected", "Actual", "Status", "Severity"]
    xlsx_format.write_header_row(worksheet, 1, headers, formatting)
    for row_index, check in enumerate(spec.get("checks") or [], start=2):
        worksheet.cell(row=row_index, column=1, value=check["id"])
        worksheet.cell(row=row_index, column=2, value=xlsx_format.sanitize_cell_text(check["label"]))
        expected = worksheet.cell(row=row_index, column=3, value=True)
        actual = worksheet.cell(row=row_index, column=4, value=check["formula"])
        actual.font = xlsx_format.font_for("formula", formatting)
        status = worksheet.cell(
            row=row_index,
            column=5,
            value=f'=IF(D{row_index}=TRUE,"PASS","FAIL")',
        )
        status.font = xlsx_format.font_for("formula", formatting)
        worksheet.cell(row=row_index, column=6, value=check.get("severity", "critical"))
        if check.get("description"):
            worksheet.cell(row=row_index, column=2).comment = Comment(str(check["description"]), "Agentii")
    last = len(spec.get("checks") or []) + 1
    overall_row = last + 2
    worksheet.cell(row=overall_row, column=1, value="Overall").font = xlsx_format.font_for("formula", formatting, bold=True)
    overall = worksheet.cell(
        row=overall_row,
        column=5,
        value=f'=IF(COUNTIF(E2:E{last},"FAIL")=0,"PASS","FAIL")',
    )
    overall.font = xlsx_format.font_for("formula", formatting, bold=True)
    worksheet.column_dimensions["A"].width = 18
    worksheet.column_dimensions["B"].width = 48
    worksheet.column_dimensions["C"].width = 10
    worksheet.column_dimensions["D"].width = 46
    worksheet.column_dimensions["E"].width = 10
    worksheet.column_dimensions["F"].width = 10


def _write_sources(workbook, spec: Mapping) -> None:
    formatting = spec.get("formatting")
    worksheet = workbook["Sources"]
    headers = ["ID", "Source", "Classification", "As of", "Published", "Citation"]
    xlsx_format.write_header_row(worksheet, 1, headers, formatting)
    for row_index, source in enumerate(spec.get("source_register") or [], start=2):
        values = [
            source.get("id", ""),
            source.get("source", ""),
            source.get("classification", ""),
            source.get("as_of", ""),
            source.get("publication_date", ""),
            source.get("citation_url", ""),
        ]
        for column, value in enumerate(values, start=1):
            cell = worksheet.cell(row=row_index, column=column, value=xlsx_format.sanitize_cell_text(value))
            cell.font = xlsx_format.font_for("formula", formatting)
    worksheet.column_dimensions["A"].width = 16
    worksheet.column_dimensions["B"].width = 46
    worksheet.column_dimensions["F"].width = 60


def _write_audit(workbook, spec: Mapping, warnings: list[str]) -> None:
    formatting = spec.get("formatting")
    worksheet = workbook["Audit"]
    xlsx_format.write_header_row(worksheet, 1, ["Schedule", "Method", "Rationale"], formatting)
    for row_index, note in enumerate(spec.get("construction_notes") or [], start=2):
        for column, key in enumerate(("schedule", "method", "rationale"), start=1):
            cell = worksheet.cell(row=row_index, column=column, value=xlsx_format.sanitize_cell_text(note.get(key, "")))
            cell.font = xlsx_format.font_for("formula", formatting)
    start = len(spec.get("construction_notes") or []) + 4
    header = worksheet.cell(row=start, column=1, value="Named ranges")
    header.font = xlsx_format.font_for("formula", formatting, bold=True)
    for offset, (name, reference) in enumerate((spec.get("named_ranges") or {}).items(), start=1):
        worksheet.cell(row=start + offset, column=1, value=name)
        worksheet.cell(row=start + offset, column=2, value=reference)
    start = start + len(spec.get("named_ranges") or {}) + 2
    worksheet.cell(row=start, column=1, value="Audit rules").font = xlsx_format.font_for("formula", formatting, bold=True)
    worksheet.cell(row=start + 1, column=1, value=spec.get("audit_attestation", {}).get("rules_version", "1.0"))
    worksheet.cell(row=start + 2, column=1, value="Numeric origins").font = xlsx_format.font_for("formula", formatting, bold=True)
    row = start + 3
    for cell_spec in spec.get("input_cells") or []:
        worksheet.cell(row=row, column=1, value=cell_spec["cell_ref"])
        worksheet.cell(row=row, column=2, value=cell_spec.get("origin", "unknown"))
        worksheet.cell(row=row, column=3, value=xlsx_format.sanitize_cell_text(xlsx_provenance.assertion(cell_spec)))
        row += 1
    if spec.get("construction_notes_status") == "not_supplied":
        worksheet.cell(row=row + 1, column=1, value="construction notes: not supplied")
        warnings.append("construction notes were not supplied; recorded as not supplied")


def _write_sensitivity_tables(workbook, spec: Mapping) -> None:
    formatting = spec.get("formatting")
    for table in spec.get("sensitivity_tables") or []:
        sheet_name = table["sheet"]
        if sheet_name not in workbook.sheetnames:
            raise GateError(f"sensitivity table references unknown sheet: {sheet_name}")
        worksheet = workbook[sheet_name]
        anchor = table["anchor_cell"].replace("$", "")
        column = column_index_from_string("".join(ch for ch in anchor if ch.isalpha()))
        row = int("".join(ch for ch in anchor if ch.isdigit()))
        worksheet.cell(row=row, column=column, value="Sensitivity").font = xlsx_format.font_for(
            "formula", formatting, bold=True
        )
        for offset, value in enumerate(table["column_values"], start=1):
            cell = worksheet.cell(row=row, column=column + offset, value=value)
            cell.font = xlsx_format.font_for("input", formatting)
        for offset, value in enumerate(table["row_values"], start=1):
            cell = worksheet.cell(row=row + offset, column=column, value=value)
            cell.font = xlsx_format.font_for("input", formatting)
        target = table["target_formula"]
        for row_offset in range(1, len(table["row_values"]) + 1):
            for column_offset in range(1, len(table["column_values"]) + 1):
                formula = target
                if "{row}" in formula or "{col}" in formula:
                    row_ref = f"{get_column_letter(column)}{row + row_offset}"
                    col_ref = f"{get_column_letter(column + column_offset)}{row}"
                    formula = formula.replace("{row}", row_ref).replace("{col}", col_ref)
                cell = worksheet.cell(row=row + row_offset, column=column + column_offset, value=formula)
                cell.font = xlsx_format.font_for("formula", formatting)


def populate_workbook(workbook, spec: Mapping, template_entry, warnings: list[str]) -> None:
    sheets = _ensure_sheets(workbook, spec)
    cover_name = next(
        sheet["name"] for sheet in spec["sheets"] if sheet.get("role") == "cover"
    )
    _write_cover(sheets[cover_name], spec, template_entry, warnings)
    for sheet_spec in spec["sheets"]:
        _write_rows(sheets[sheet_spec["name"]], sheet_spec, spec)
    _write_inputs(workbook, spec, warnings)
    _write_formulas(workbook, spec)
    _write_named_ranges(workbook, spec)
    _write_checks(workbook, spec)
    _write_sources(workbook, spec)
    _write_audit(workbook, spec, warnings)
    _write_sensitivity_tables(workbook, spec)


# --------------------------------------------------------------------------
# Build


def _resolve_template(spec: Mapping, template_ref: str | None, warnings: list[str]):
    registry = TemplateRegistry.load()
    declared = spec.get("template") or {}
    template_id = declared.get("id", "house-3statement")
    version = declared.get("version")
    if template_ref:
        if "@" in template_ref:
            template_id, version = template_ref.split("@", 1)
        else:
            template_id = template_ref
    entry, substituted = registry.resolve_or_house(template_id, version, "xlsx")
    if substituted:
        warnings.append(f"template {template_id} unavailable; house template {entry.id} substituted")
    if version and entry.version != version:
        raise GateError(f"template version mismatch: spec asks {version}, registry has {entry.version}")
    if not entry.tokens_version:
        raise GateError(f"template {entry.id} has no token version")
    token_file = kit_root() / "templates" / "design-tokens.json"
    if token_file.is_file():
        import json as _json

        expected = _json.loads(token_file.read_text(encoding="utf-8")).get("version")
        if expected and entry.tokens_version != expected:
            raise GateError(f"template {entry.id} was built for tokens {entry.tokens_version}, kit tokens are {expected}")
    return entry


def _check_wiring(spec: Mapping, template_entry, template_file: Path) -> list[str]:
    findings: list[str] = []
    if not spec.get("construction_notes"):
        findings.append("template: workbook carries no construction notes")
    if not spec.get("named_ranges"):
        findings.append("template: workbook declares no named ranges for cross-sheet wiring")
    if not template_file.is_file():
        findings.append(f"template: file missing for {template_entry.id}")
    if spec.get("construction_notes_status") == "not_supplied":
        findings.append("template: construction notes not supplied (warning)")
    skipped = [str(ref) for ref in spec.get("template_skipped_formulas") or []]
    if skipped:
        findings.append(
            "template: "
            f"{len(skipped)} core formula(s) not injected because their sheets are absent "
            f"({', '.join(skipped[:5])}{'...' if len(skipped) > 5 else ''}) (warning)"
        )
    return findings


def _workbook_chart_gate(spec: Mapping, chart_report: Mapping | None, extra: str | None):
    result = og.gate_chart(spec.get("charts") or [], chart_report)
    if extra:
        return GateResult("chart", "fail", list(result.findings) + [extra], result.evidence)
    return result


def build_workbook(
    *,
    spec_path: str | Path,
    out_path: str | Path,
    template_ref: str | None = None,
    workspace: Path | None = None,
    recalc: bool = True,
    write_summary: bool = True,
    overwrite: bool = False,
) -> dict:
    spec_path = Path(spec_path)
    out_path = Path(out_path)
    if out_path.exists() and not overwrite:
        raise UsageError(f"refusing to overwrite an existing artifact: {out_path.name}; build a new version")
    spec = load_spec(spec_path)
    warnings: list[str] = []

    provenance = xlsx_provenance.require_as_of(spec)
    xlsx_provenance.require_sources(spec)
    template_entry = _resolve_template(spec, template_ref, warnings)
    template_file = kit_root() / template_entry.path
    spec = template_model.apply_contract(spec, template_entry)
    value_bridge_chart_issue = None
    if spec.get("model_kind") == "value-bridge" and not any(
        str(chart.get("type") or chart.get("chart_type")) == "waterfall"
        for chart in spec.get("charts") or []
    ):
        value_bridge_chart_issue = (
            "chart: value-bridge workbook must carry a native waterfall chart (SC-043)"
        )
    # The template supplies the core calculation arc; the provenance gate must
    # evaluate the merged spec, not the caller's partial one (FR-030/FR-037).
    xlsx_provenance.require_numeric_provenance(spec)
    formula_survival.require_formulas(spec)
    wiring = _check_wiring(spec, template_entry, template_file)
    blocking_wiring = [finding for finding in wiring if "(warning)" not in finding]
    if blocking_wiring:
        raise GateError("template gate failed: " + "; ".join(blocking_wiring))

    run_dir = quarantine_dir() / f"xlsx-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True)
    temp_path = run_dir / out_path.name

    workbook = openpyxl.Workbook()
    workbook.properties.title = spec["title"]
    workbook.properties.creator = f"Agentii Office Kernel {KERNEL_VERSION}"
    workbook.properties.subject = f"{spec['model_kind']} model for {spec['primary_ticker']}"
    workbook.properties.description = "Generated by spec 073; formulas are live."
    populate_workbook(workbook, spec, template_entry, warnings)
    chart_report = xlsx_charts.add_charts(workbook, spec)
    dashboard_info = xlsx_charts.add_dashboard(workbook, spec)
    warnings.extend(dashboard_info.get("not_applied") or [])
    workbook.save(temp_path)

    # Recalculate a copy: LibreOffice's rewrite is non-deterministic for chart
    # axis ids, so the delivered artifact stays the openpyxl package. The
    # verification copy proves zero formula errors and every check ties; its
    # cached results are then injected into the delivered package (FR-029).
    verify_path = run_dir / f"verify-{out_path.name}"
    shutil.copyfile(temp_path, verify_path)
    recalc_result = recalc_report(verify_path) if recalc else {
        "status": "not_run",
        "total_formulas": 0,
        "total_errors": 0,
        "not_computed": [],
    }
    checks = read_checks(verify_path) if recalc else {"checks": [], "checks_status": "FAIL"}
    recalc_result.update(checks)

    audit = xlsx_audit.audit_workbook(verify_path, spec=spec)
    cached = xlsx_cached.inject_cached_values(temp_path, verify_path)
    if cached["missing"]:
        recalc_result["not_computed"] = sorted(
            set(recalc_result.get("not_computed") or []) | set(cached["missing"])
        )

    runner = GateRunner(
        (
            "as-of",
            "structure",
            "numeric-provenance",
            "formula-error",
            "hardcode",
            "checks-tie",
            "chart",
            "source",
            "template",
            "office-compat",
        )
    )
    runner.run_sequence(
        {
            "as-of": lambda: og.gate_as_of(spec),
            "structure": lambda: og.gate_structure(temp_path, "xlsx"),
            "numeric-provenance": lambda: og.gate_numeric_provenance(spec),
            "formula-error": lambda: og.gate_formula_error(recalc_result),
            "hardcode": lambda: og.gate_hardcode(spec),
            "checks-tie": lambda: og.gate_checks_tie(recalc_result),
            "chart": lambda: _workbook_chart_gate(spec, chart_report, value_bridge_chart_issue),
            "source": lambda: og.gate_source(spec),
            "template": lambda: GateResult("template", "warn" if wiring else "pass", wiring, {}),
            "office-compat": lambda: og.gate_office_compat(temp_path, "xlsx"),
        }
    )
    if audit.get("critical", 0):
        runner.run(
            "numeric-provenance",
            lambda: GateResult(
                "numeric-provenance",
                "fail",
                [finding["message"] for finding in audit.get("findings", []) if finding.get("severity") == "critical"],
                {},
            ),
        )
    blocking = runner.blocking_failure()
    if blocking is not None:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise GateError(f"blocking gate {blocking.id} failed: " + "; ".join(blocking.findings))

    # Deliver.
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(temp_path), str(out_path))

    token_file = kit_root() / "templates" / "design-tokens.json"
    token_hash = mf.sha256_file(token_file) if token_file.is_file() else mf.sha256_file(spec_path)
    profile_path = kit_root() / "plugins" / "vertical-plugins" / "office-profiles" / f"{template_entry.vertical}.yaml"
    profile = {"id": template_entry.vertical, "version": "1.0.0"}
    profile_hash = None
    if profile_path.is_file():
        try:
            profile_doc = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            profile_doc = {}
        profile["id"] = profile_doc.get("id", template_entry.vertical)
        profile["version"] = profile_doc.get("profile_version", "1.0.0")
        profile_hash = mf.sha256_file(profile_path)
    manifest = mf.new_manifest(
        artifact_path=out_path,
        artifact_type="xlsx",
        spec_version=spec["spec_version"],
        spec_hash=mf.sha256_file(spec_path),
        model_kind=spec["model_kind"],
        template={
            "id": template_entry.id,
            "version": template_entry.version,
            "profile_version": "1.0.0",
            "source_hash": mf.sha256_file(template_file) if template_file.is_file() else mf.sha256_file(spec_path),
            "ingested": bool(spec.get("template_ingested")),
            "injected_formulas": int(spec.get("template_injected_formulas") or 0),
            "skipped_formulas": [str(ref) for ref in spec.get("template_skipped_formulas") or []],
        },
        tokens={"version": template_entry.tokens_version, "hash": token_hash},
        profile=profile,
        source_hashes=[mf.sha256_file(spec_path)]
        + ([mf.sha256_file(template_file)] if template_file.is_file() else [])
        + ([profile_hash] if profile_hash else []),
        as_of_date=spec["as_of_date"],
        as_of_cutoff=spec.get("as_of_cutoff"),
        as_of_gate=xlsx_provenance.as_of_gate_record(spec),
        model_hash=mf.sha256_file(out_path),
        gates=runner.to_manifest(),
        warnings=warnings,
        recalc={
            "status": "success" if recalc_result.get("status") == "success" else recalc_result.get("status", "not_run"),
            "total_formulas": int(recalc_result.get("total_formulas", 0)),
            "total_errors": int(recalc_result.get("total_errors", 0)),
            "not_computed": list(recalc_result.get("not_computed") or []),
        },
        qc={
            "status": "passed" if audit.get("ok") else "warnings",
            "findings_summary": audit.get("summary", {}),
        },
    )
    try:
        model_values.write_values(out_path, verify_path)
    except Exception as exc:  # the sidecar is a fallback, not a delivery gate
        warnings.append(f"model values sidecar not written: {type(exc).__name__}: {exc}")
    manifest["warnings"] = list(warnings)
    payload_issues = mf.manifest_payload_issues(manifest)
    if payload_issues:
        out_path.unlink(missing_ok=True)
        shutil.rmtree(run_dir, ignore_errors=True)
        raise GateError("manifest: " + "; ".join(payload_issues))
    mf.record_gate(manifest, "manifest", "pass", [])
    mf.write_manifest(
        out_path,
        manifest,
        source_files={
            "spec": spec_path,
            "template": template_file,
            "tokens": token_file,
            "profile": profile_path,
        },
    )

    summary_path = None
    if write_summary:
        summary_path = _write_summary(out_path, spec, manifest, audit, recalc_result)

    shutil.rmtree(run_dir, ignore_errors=True)
    return {
        "ok": True,
        "artifact": str(out_path),
        "manifest": str(mf.manifest_path(out_path)),
        "summary_path": str(summary_path) if summary_path else None,
        "gates": {**runner.summary(), "manifest": "pass"},
        "recalc": recalc_result,
        "audit": audit,
        "cached_values": cached,
        "warnings": warnings,
    }


def adopt_existing_model(
    *,
    model_path: str | Path,
    out_path: str | Path,
    spec: Mapping | None = None,
    as_of_date: str | None = None,
    template_id: str = "house-3statement",
) -> dict:
    """Adopt an analyst-supplied model without inferring its construction logic.

    Formulas, checks and layout are reused byte-for-byte. The manifest records
    construction notes as `not_supplied` and carries a warning; no rationale is
    invented for a method the analyst did not document.
    """
    model_path = Path(model_path)
    out_path = Path(out_path)
    if not model_path.is_file():
        raise UsageError(f"analyst model not found: {model_path}")
    if out_path.exists():
        raise UsageError(f"refusing to overwrite an existing artifact: {out_path.name}")
    try:
        workbook = openpyxl.load_workbook(model_path)
        workbook.close()
    except Exception as exc:
        raise GateError(f"analyst model cannot be opened: {exc}") from exc
    registry = TemplateRegistry.load()
    entry = registry.resolve(template_id)
    token_version = entry.tokens_version
    date = as_of_date or (spec or {}).get("as_of_date")
    if not date:
        raise UsageError("adopt_existing_model requires an as_of_date")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(model_path, out_path)
    run_dir = quarantine_dir() / f"adopt-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    verify = run_dir / f"verify-{out_path.name}"
    shutil.copyfile(out_path, verify)
    adopted_recalc = recalc_report(verify)
    recalc_status = str(adopted_recalc.get("status", "not_run"))
    if recalc_status == "errors_found":
        shutil.rmtree(run_dir, ignore_errors=True)
        out_path.unlink(missing_ok=True)
        raise GateError(
            "adopted model has live formula errors and cannot be delivered: "
            + ", ".join(adopted_recalc.get("errors") or [])[:500]
        )
    unverified = recalc_status != "success"
    if not unverified:
        xlsx_cached.inject_cached_values(out_path, verify)
    shutil.rmtree(run_dir, ignore_errors=True)
    audit = xlsx_audit.audit_workbook(out_path)
    if int(audit.get("summary", {}).get("critical", 0)) > 0:
        out_path.unlink(missing_ok=True)
        raise GateError(
            "critical audit findings block adopting this model: "
            + "; ".join(
                finding["message"] for finding in audit.get("findings", []) if finding.get("severity") == "critical"
            )
        )
    recalc_findings = (
        [f"recalc: analyst model delivered unverified ({recalc_status}); cached values are absent"]
        if unverified
        else []
    )
    runner = GateRunner(("structure", "office-compat", "template", "formula-error", "manifest"))
    runner.run_sequence(
        {
            "structure": lambda: og.gate_structure(out_path, "xlsx"),
            "office-compat": lambda: og.gate_office_compat(out_path, "xlsx"),
            "template": lambda: GateResult("template", "warn", ["template: construction notes not supplied"], {}),
            "formula-error": lambda: GateResult(
                "formula-error", "warn" if unverified else "pass", recalc_findings, {}
            ),
            "manifest": lambda: GateResult("manifest", "pass", [], {}),
        }
    )
    runner.require_pass()
    warning = "construction notes not supplied: analyst model adopted without an inferred rationale"
    warnings = [warning] + recalc_findings
    manifest = mf.new_manifest(
        artifact_path=out_path,
        artifact_type="xlsx",
        spec_version="2.0",
        spec_hash=mf.sha256_file(model_path),
        template={"id": entry.id, "version": entry.version},
        tokens={
            "version": token_version,
            "hash": mf.sha256_file(kit_root() / "templates" / "design-tokens.json")
            if (kit_root() / "templates" / "design-tokens.json").is_file()
            else mf.sha256_file(model_path),
        },
        profile={"id": "analyst-supplied", "version": "1.0.0"},
        source_hashes=[mf.sha256_file(model_path)],
        as_of_date=date,
        status="unverified" if unverified else "built",
        model_hash=mf.sha256_file(out_path),
        gates=runner.to_manifest(),
        warnings=warnings,
        recalc={
            "status": recalc_status,
            "total_formulas": int(adopted_recalc.get("total_formulas", 0)),
            "total_errors": int(adopted_recalc.get("total_errors", 0)),
            "not_computed": list(adopted_recalc.get("not_computed") or []),
        },
        qc={
            "status": "not_run" if unverified else ("passed" if audit.get("ok") else "warnings"),
            "findings_summary": audit.get("summary", {}),
        },
        gate_profile="analyst-supplied",
    )
    if not unverified:
        try:
            model_values.write_values(out_path, out_path)
        except Exception as exc:  # the sidecar is a fallback, not a delivery gate
            warnings.append(f"model values sidecar not written: {type(exc).__name__}: {exc}")
    manifest["warnings"] = list(warnings)
    payload_issues = mf.manifest_payload_issues(manifest)
    if payload_issues:
        out_path.unlink(missing_ok=True)
        raise GateError("manifest: " + "; ".join(payload_issues))
    mf.write_manifest(
        out_path,
        manifest,
        source_files={
            "source": model_path,
            "tokens": kit_root() / "templates" / "design-tokens.json",
        },
    )
    return {
        "ok": True,
        "artifact": str(out_path),
        "manifest": str(mf.manifest_path(out_path)),
        "construction_notes_status": "not_supplied",
        "unverified": unverified,
        "warnings": warnings,
        "audit": audit,
    }


def _write_summary(out_path: Path, spec: Mapping, manifest: Mapping, audit: Mapping, recalc: Mapping) -> Path:
    summary = out_path.with_name(spec["companion_summary"]["path"])
    checks_run = ", ".join(f"{gate['id']}={gate['status']}" for gate in manifest.get("gates", []))
    assumptions = [f"- {cell['cell_ref']}: {cell.get('rationale', '')}" for cell in spec.get("input_cells") or [] if cell.get("origin") == "assumption"]
    coverage = [f"- {source['id']}: {source['source']}" for source in spec.get("source_register") or []]
    warnings = [f"- {warning}" for warning in manifest.get("warnings") or []]
    lines = [
        f"# {spec['title']} — build summary",
        "",
        "## What was built",
        "",
        f"- Model: {spec['model_kind']} for {spec['primary_ticker']} as of {spec['as_of_date']}",
        f"- Workbook: {out_path.name}",
        f"- Sheets: {', '.join(sheet['name'] for sheet in spec['sheets'])}",
        "",
        "## Checks run",
        "",
        checks_run,
        f"- recalc: {recalc.get('status')} ({recalc.get('total_formulas', 0)} formulas, {recalc.get('total_errors', 0)} errors)",
        f"- audit: {'pass' if audit.get('ok') else 'findings'} ({audit.get('finding_count', 0)})",
        "",
        "## Assumptions",
        "",
        *(assumptions or ["- none"]),
        "",
        "## Source coverage",
        "",
        *(coverage or ["- none"]),
        "",
        "## Unresolved warnings",
        "",
        *(warnings or ["- none"]),
        "",
        "## File paths",
        "",
        f"- Workbook: {out_path.name}",
        f"- Manifest: {mf.manifest_path(out_path).name}",
        "",
        "*LibreOffice recalculation can differ from Microsoft Excel in a small number of functions; the manifest records recalc status.*",
        "",
    ]
    summary.write_text("\n".join(lines), encoding="utf-8")
    return summary
