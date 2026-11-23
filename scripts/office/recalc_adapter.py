"""Adapter around the kit's LibreOffice recalc script (FR-062)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from .paths import RecalcError, kit_root

FORMULA_ERRORS = ("#DIV/0!", "#REF!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!", "#SPILL!", "#CALC!")


def _load_recalc():
    path = kit_root() / "scripts" / "recalc.py"
    if not path.is_file():
        raise RecalcError(f"recalc script not found: {path}")
    spec = importlib.util.spec_from_file_location("agentii_kit_recalc", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def recalculate(path: str | Path, timeout: int = 90) -> bool:
    module = _load_recalc()
    return bool(module.recalc(str(path), timeout=timeout))


def recalc_report(path: str | Path) -> dict:
    """Recalculate, then report formulas, live errors and uncomputed cells."""
    import openpyxl

    result = {
        "status": "success",
        "total_formulas": 0,
        "total_errors": 0,
        "not_computed": [],
        "errors": [],
    }
    try:
        ok = recalculate(path)
    except RecalcError:
        result["status"] = "unavailable"
        return result
    if not ok:
        result["status"] = "not_run"
        return result

    formulas = openpyxl.load_workbook(path, data_only=False)
    total = 0
    for worksheet in formulas.worksheets:
        for row in worksheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    total += 1
    formulas.close()
    result["total_formulas"] = total

    values = openpyxl.load_workbook(path, data_only=True)
    not_computed: list[str] = []
    errors: list[str] = []
    for worksheet in values.worksheets:
        for row in worksheet.iter_rows():
            for cell in row:
                value = cell.value
                if isinstance(value, str) and value.strip() in FORMULA_ERRORS:
                    errors.append(f"{worksheet.title}!{cell.coordinate}={value}")
                elif cell.value is None:
                    # A formula cell without a cached value: reported by coordinate
                    # from the formula pass below.
                    continue
    values.close()

    formula_book = openpyxl.load_workbook(path, data_only=False)
    value_book = openpyxl.load_workbook(path, data_only=True)
    for worksheet in formula_book.worksheets:
        value_sheet = value_book[worksheet.title]
        for row in worksheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    if value_sheet[cell.coordinate].value is None:
                        not_computed.append(f"{worksheet.title}!{cell.coordinate}")
    formula_book.close()
    value_book.close()

    result["total_errors"] = len(errors)
    result["errors"] = errors[:200]
    result["not_computed"] = not_computed[:200]
    result["status"] = "success" if not errors and not not_computed else "errors_found"
    return result


def read_checks(path: str | Path) -> dict:
    """Read the Checks sheet status cells after recalc."""
    import openpyxl

    workbook = openpyxl.load_workbook(path, data_only=True)
    if "Checks" not in workbook.sheetnames:
        workbook.close()
        return {"checks": [], "checks_status": "FAIL"}
    sheet = workbook["Checks"]
    checks = []
    overall = None
    for row in sheet.iter_rows(min_row=2, max_col=6):
        check_id = row[0].value
        label = row[1].value
        status = row[4].value if len(row) > 4 else None
        if check_id in (None, "") and status in (None, ""):
            continue
        if str(check_id).lower() in {"overall", "status"}:
            overall = status
            continue
        if check_id is None:
            continue
        severity = row[5].value if len(row) > 5 else "critical"
        checks.append(
            {
                "id": str(check_id),
                "label": str(label or ""),
                "passed": str(status).upper() == "PASS",
                "severity": str(severity or "critical"),
            }
        )
    if overall is None:
        overall = "PASS" if checks and all(check["passed"] for check in checks) else "FAIL"
    workbook.close()
    return {"checks": checks, "checks_status": overall}
