"""Formula-survival rules (FR-056, R3).

Only the v1 calculation-engine function set is allowed in core model formulas.
Modern dynamic-array functions are refused rather than shipped as `#NAME?`.
"""
from __future__ import annotations

import re
from typing import Mapping

from .paths import GateError

ALLOWED_FUNCTIONS = {
    "ABS", "AND", "AVERAGE", "CHOOSE", "COUNT", "COUNTA", "COUNTIF", "COUNTIFS",
    "FV", "HLOOKUP", "IF", "IFERROR", "IFNA", "INDEX", "IRR", "LOOKUP", "MATCH",
    "MAX", "MEDIAN", "MIN", "NOT", "NPV", "OR", "PMT", "PV", "RATE", "ROUND",
    "ROUNDDOWN", "ROUNDUP", "SIGN", "SUM", "SUMIF", "SUMIFS", "SUMPRODUCT",
    "TRUE", "FALSE", "VLOOKUP", "XNPV", "XIRR",
}
FORBIDDEN_FUNCTIONS = {
    "FILTER", "LAMBDA", "LET", "SEQUENCE", "SORT", "SORTBY", "TEXTSPLIT",
    "UNIQUE", "XLOOKUP", "XMATCH",
}
FUNCTION_RE = re.compile(r"(?<![A-Za-z0-9_.])(?:_xlfn\.)?([A-Z][A-Z0-9.]*)\s*\(")


def formula_issues(formula: str) -> list[str]:
    if not isinstance(formula, str) or not formula.startswith("="):
        return []
    if "#NAME?" in formula:
        return [f"formula contains #NAME?: {formula}"]
    issues = []
    for name in FUNCTION_RE.findall(formula.upper()):
        if name in FORBIDDEN_FUNCTIONS:
            issues.append(f"formula uses forbidden function {name}: {formula}")
        elif name not in ALLOWED_FUNCTIONS:
            issues.append(f"formula uses unsupported function {name}: {formula}")
    return issues


def require_formulas(spec: Mapping) -> None:
    issues = []
    for cell in spec.get("formula_cells") or []:
        issues.extend(
            f"{cell.get('cell_ref')}: {issue}" for issue in formula_issues(str(cell.get("formula", "")))
        )
    for check in spec.get("checks") or []:
        issues.extend(
            f"check {check.get('id')}: {issue}" for issue in formula_issues(str(check.get("formula", "")))
        )
    if issues:
        raise GateError("formula-survival gate failed: " + "; ".join(issues))
