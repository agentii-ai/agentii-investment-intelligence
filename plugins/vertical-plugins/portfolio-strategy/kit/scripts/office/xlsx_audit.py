"""Independent workbook audit (FR-060–FR-065, FR-069).

The audit reads the saved artifact, pins every finding to a cell, ranks it by
severity and blocks delivery on a critical finding. It never modifies the source;
an annotated copy is written only on request.
"""
from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path
from typing import Mapping

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import PatternFill

from . import xlsx_provenance
from .recalc_adapter import FORMULA_ERRORS
from .paths import GateError, UsageError, quarantine_dir

ERROR_VALUES = set(FORMULA_ERRORS)
SEVERITY_ORDER = {"critical": 0, "important": 1, "minor": 2}
TOTAL_LABELS = ("total", "subtotal", "sum", "net", "overall")


def _finding(rule: str, severity: str, message: str, *, sheet: str = "", cell: str = "", fix: str = "", **extra) -> dict:
    finding = {
        "rule": rule,
        "severity": severity,
        "message": message,
        "sheet": sheet,
        "cell": cell,
        "fix": fix,
    }
    finding.update(extra)
    return finding


def _looks_like_total(formula: str) -> bool:
    return bool(re.search(r"SUM\(|SUBTOTAL\(|\+", formula.upper()))


def external_links(path: str | Path) -> list[str]:
    """List external workbook links without following them."""
    import zipfile

    path = Path(path)
    links: list[str] = []
    try:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.startswith("xl/externalLinks/"):
                    links.append(name)
            try:
                workbook_xml = archive.read("xl/workbook.xml").decode("utf-8", "replace")
            except KeyError:
                return links
    except (OSError, zipfile.BadZipFile):
        return links
    links.extend(re.findall(r'r:id="[^"]+"[^>]*Target="(https?://[^"]+)"', workbook_xml))
    return links


def _scan_formulas(workbook) -> list[dict]:
    findings: list[dict] = []
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                value = cell.value
                if not isinstance(value, str) or not value.startswith("="):
                    continue
                ref = f"{sheet.title}!{cell.coordinate}"
                if "#REF!" in value:
                    findings.append(
                        _finding("BROKEN_REF", "critical", f"{ref} contains a broken reference", sheet=sheet.title, cell=cell.coordinate, fix="Repair the reference or remove the row")
                    )
                if "[" in value and "]" in value:
                    findings.append(
                        _finding("EXTERNAL_LINK", "important", f"{ref} references an external workbook", sheet=sheet.title, cell=cell.coordinate, fix="Convert the link to a sourced input")
                    )
                if re.search(rf"\b{cell.coordinate}\b", value):
                    findings.append(
                        _finding("CIRCULAR_REF", "critical", f"{ref} references itself", sheet=sheet.title, cell=cell.coordinate, fix="Remove the circular reference")
                    )
                if value.count("(") != value.count(")"):
                    findings.append(
                        _finding("FORMULA_SYNTAX", "critical", f"{ref} has unbalanced parentheses", sheet=sheet.title, cell=cell.coordinate, fix="Correct the formula")
                    )
    return findings


def _scan_values(workbook) -> list[dict]:
    findings: list[dict] = []
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                value = cell.value
                if isinstance(value, str) and value.strip() in ERROR_VALUES:
                    findings.append(
                        _finding(
                            "FORMULA_ERROR",
                            "critical",
                            f"{sheet.title}!{cell.coordinate} evaluates to {value}",
                            sheet=sheet.title,
                            cell=cell.coordinate,
                            fix="Fix the formula or its inputs",
                        )
                    )
    return findings


def _scan_checks(workbook) -> list[dict]:
    findings: list[dict] = []
    if "Checks" not in workbook.sheetnames:
        return findings
    sheet = workbook["Checks"]
    for row in sheet.iter_rows(min_row=2, max_col=6):
        check_id = row[0].value
        if not check_id or str(check_id).lower() == "overall":
            continue
        status = row[4].value
        if isinstance(status, str) and status.upper() == "FAIL":
            findings.append(
                _finding(
                    "CHECK_FAILED",
                    "critical",
                    f"check {check_id} is FALSE",
                    sheet="Checks",
                    cell=f"E{row[0].row}",
                    fix="Fix the model so the check ties",
                )
            )
    return findings


def _scan_spec(spec: Mapping, workbook, values_workbook=None, tolerance: float = 0.001) -> list[dict]:
    findings: list[dict] = []
    # Pasted model values and formula presence.
    for cell_spec in spec.get("formula_cells") or []:
        sheet_name, address = cell_spec["cell_ref"].split("!", 1)
        sheet_name = sheet_name.strip("'")
        if sheet_name not in workbook.sheetnames:
            findings.append(
                _finding("MISSING_SHEET", "critical", f"{cell_spec['cell_ref']} names a missing sheet", sheet=sheet_name, cell=address.replace("$", ""), fix="Add the sheet or correct the reference")
            )
            continue
        cell = workbook[sheet_name][address.replace("$", "")]
        if not (isinstance(cell.value, str) and cell.value.startswith("=")):
            findings.append(
                _finding(
                    "MODEL_PASTED_VALUE",
                    "critical",
                    f"{cell_spec['cell_ref']} should be a {cell_spec.get('category')} formula but holds a literal",
                    sheet=sheet_name,
                    cell=address.replace("$", ""),
                    fix="Replace the value with the declared formula",
                )
            )
    # Input provenance and reconciliation.
    source_index = xlsx_provenance.source_index(spec)
    for cell_spec in spec.get("input_cells") or []:
        sheet_name, address = cell_spec["cell_ref"].split("!", 1)
        sheet_name = sheet_name.strip("'")
        address = address.replace("$", "")
        if sheet_name not in workbook.sheetnames:
            continue
        cell = workbook[sheet_name][address]
        if cell_spec.get("origin") not in {"extraction", "assumption"}:
            findings.append(
                _finding("NO_PROVENANCE", "critical", f"{cell_spec['cell_ref']} has no declared origin", sheet=sheet_name, cell=address, fix="Declare extraction with verification or an assumption with a rationale")
            )
        elif cell_spec["origin"] == "extraction" and not cell_spec.get("verification"):
            findings.append(
                _finding("NO_PROVENANCE", "critical", f"{cell_spec['cell_ref']} is an extraction without verification", sheet=sheet_name, cell=address, fix="Record source, page/cell, extractor and verified_at")
            )
        elif cell_spec["origin"] == "assumption" and not cell_spec.get("rationale"):
            findings.append(
                _finding("NO_PROVENANCE", "important", f"{cell_spec['cell_ref']} is an assumption without a rationale", sheet=sheet_name, cell=address, fix="Record who chose the assumption and why")
            )
        if cell.comment is None and cell_spec.get("source_id"):
            findings.append(
                _finding("MISSING_SOURCE_NOTE", "important", f"{cell_spec['cell_ref']} has a source id but no source note", sheet=sheet_name, cell=address, fix="Attach the source note")
            )
        source = source_index.get(cell_spec.get("source_id", ""))
        if source and source.get("classification") in {"filing", "pipeline", "market_data"}:
            expected = cell_spec.get("value")
            actual = cell.value
            if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
                if abs(float(actual) - float(expected)) > max(float(tolerance), abs(float(expected)) * 1e-6):
                    findings.append(
                        _finding(
                            "RECONCILIATION_DIVERGENCE",
                            "important",
                            f"{cell_spec['cell_ref']} is {actual} but the declared {source.get('classification')} value is {expected}",
                            sheet=sheet_name,
                            cell=address,
                            fix="Reconcile the workbook to the source or record the adjustment",
                        )
                    )
    # Independent source snapshot: the source value, not the spec input value.
    for item in spec.get("source_values") or []:
        try:
            sheet_name, address = str(item["cell_ref"]).split("!", 1)
        except ValueError:
            continue
        sheet_name = sheet_name.strip("'")
        address = address.replace("$", "")
        if sheet_name not in workbook.sheetnames:
            continue
        actual = workbook[sheet_name][address].value
        expected = item.get("value")
        if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
            if abs(float(actual) - float(expected)) > max(float(tolerance), abs(float(expected)) * 1e-6):
                findings.append(
                    _finding(
                        "RECONCILIATION_DIVERGENCE",
                        "important",
                        f"{item['cell_ref']} is {actual} but the source snapshot is {expected}",
                        sheet=sheet_name,
                        cell=address,
                        fix="Reconcile the workbook to the source snapshot or record the adjustment",
                    )
                )
    # Look-ahead.
    for leak in xlsx_provenance.lookahead_inputs(spec):
        findings.append(
            _finding("LOOKAHEAD_SOURCE", "critical", f"source after the as-of cutoff: {leak}", fix="Remove the source or move the cutoff")
        )
    # Units and number formats.
    formatting = spec.get("formatting") or {}
    if formatting.get("percent_format") and "%" not in str(formatting["percent_format"]):
        findings.append(_finding("UNIT_FORMAT", "minor", "percent format does not contain %", fix="Use a percent number format"))
    if formatting.get("currency_format") and "," not in str(formatting["currency_format"]):
        findings.append(_finding("UNIT_FORMAT", "minor", "currency format has no thousands separator", fix="Use an institutional number format"))
    return findings


def _summary(findings: list[dict]) -> dict:
    summary = {"critical": 0, "important": 0, "minor": 0}
    for finding in findings:
        summary[finding["severity"]] = summary.get(finding["severity"], 0) + 1
    return summary


def audit_workbook(
    path: str | Path,
    *,
    spec: Mapping | None = None,
    annotated: str | Path | None = None,
    tolerance: float = 0.001,
    recalc_if_uncached: bool = True,
) -> dict:
    path = Path(path)
    if not path.is_file():
        raise UsageError(f"workbook not found: {path}")
    try:
        workbook = openpyxl.load_workbook(path, data_only=False)
    except Exception as exc:
        raise GateError(f"workbook cannot be opened: {exc}") from exc

    findings = _scan_formulas(workbook)
    recalc_used = False
    audit_copy = None
    run_dir = None
    values = None
    try:
        values = openpyxl.load_workbook(path, data_only=True)
        uncached = any(
            isinstance(cell.value, str)
            and cell.value.startswith("=")
            and values[worksheet.title][cell.coordinate].value is None
            for worksheet in workbook.worksheets
            for row in worksheet.iter_rows()
            for cell in row
        )
        if uncached and recalc_if_uncached:
            from .recalc_adapter import recalculate

            run_dir = quarantine_dir() / f"audit-{uuid.uuid4().hex[:8]}"
            run_dir.mkdir(parents=True, exist_ok=True)
            audit_copy = run_dir / path.name
            shutil.copyfile(path, audit_copy)
            if recalculate(audit_copy):
                values.close()
                values = openpyxl.load_workbook(audit_copy, data_only=True)
                recalc_used = True
            else:
                findings.append(
                    _finding(
                        "RECALC_UNAVAILABLE",
                        "critical",
                        "formula cells have no cached values and LibreOffice recalculation was unavailable",
                        fix="Install LibreOffice and re-run the audit",
                    )
                )
        findings.extend(_scan_values(values))
        findings.extend(_scan_checks(values))
    except Exception as exc:
        findings.append(
            _finding(
                "AUDIT_UNVERIFIED",
                "critical",
                f"formula values and Checks could not be verified: {type(exc).__name__}: {exc}",
                fix="Repair the workbook or install LibreOffice, then re-run the audit",
            )
        )
    if spec is not None:
        findings.extend(_scan_spec(spec, workbook, values, tolerance))
    if values is not None:
        values.close()
    if run_dir is not None:
        shutil.rmtree(run_dir, ignore_errors=True)

    findings.sort(key=lambda item: (SEVERITY_ORDER.get(item["severity"], 9), item["sheet"], item["cell"]))
    summary = _summary(findings)
    result = {
        "ok": summary["critical"] == 0,
        "finding_count": len(findings),
        "summary": summary,
        "findings": findings,
        "external_links": external_links(path),
        "recalc_errors": [finding["message"] for finding in findings if finding["rule"] == "FORMULA_ERROR"],
        "rules_version": "1.0",
        "recalc_used": recalc_used,
    }

    if annotated:
        annotated_path = Path(annotated)
        fills = {
            "critical": PatternFill(fill_type="solid", start_color="FFFFC7CE", end_color="FFFFC7CE"),
            "important": PatternFill(fill_type="solid", start_color="FFFFEB9C", end_color="FFFFEB9C"),
            "minor": PatternFill(fill_type="solid", start_color="FFDDEBF7", end_color="FFDDEBF7"),
        }
        for finding in findings:
            if not finding.get("sheet") or not finding.get("cell"):
                continue
            if finding["sheet"] not in workbook.sheetnames:
                continue
            cell = workbook[finding["sheet"]][finding["cell"]]
            cell.comment = Comment(f"{finding['rule']}: {finding['message']}\nFix: {finding['fix']}", "Agentii audit")
            cell.fill = fills.get(finding["severity"], fills["minor"])
        annotated_path.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(annotated_path)
        result["annotated"] = str(annotated_path)

    workbook.close()
    return result


def render_summary(result: Mapping) -> str:
    lines = [
        f"Audit: {result.get('finding_count', 0)} findings "
        f"(critical {result['summary']['critical']}, important {result['summary']['important']}, minor {result['summary']['minor']})",
    ]
    for finding in result.get("findings", [])[:50]:
        location = f"{finding['sheet']}!{finding['cell']}" if finding.get("sheet") else "workbook"
        lines.append(f"- [{finding['severity']}] {finding['rule']} {location}: {finding['message']}")
    return "\n".join(lines)
