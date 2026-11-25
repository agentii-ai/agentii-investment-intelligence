"""Deterministic benchmark checks (FR-147).

Checks are file-level and reproducible: they never call a model. A task's reference
answer must pass 100% of its checks before the task is admitted to the suite.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping


@dataclass
class CheckResult:
    id: str
    status: str  # pass | fail | not_run
    evidence: str = ""

    def to_dict(self) -> dict:
        payload = {"id": self.id, "status": self.status}
        if self.evidence:
            payload["evidence"] = self.evidence
        return payload


def file_exists(path: Path) -> CheckResult | None:
    return None if path.exists() else CheckResult("file-exists", "fail", f"missing {path.name}")


def check_openable(path: Path, kind: str) -> CheckResult:
    """The deliverable opens as a valid OOXML package."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
    except (OSError, zipfile.BadZipFile) as exc:
        return CheckResult("opens-without-repair", "fail", str(exc))
    marker = "xl/workbook.xml" if kind == "xlsx" else "ppt/presentation.xml"
    status = "pass" if marker in names else "fail"
    return CheckResult("opens-without-repair", status, f"marker {marker}")


def check_no_formula_errors(recalc: Mapping | None) -> CheckResult:
    if not recalc:
        return CheckResult("zero-formula-errors", "not_run", "no recalc")
    if recalc.get("status") != "success":
        return CheckResult("zero-formula-errors", "fail", f"recalc {recalc.get('status')}")
    errors = int(recalc.get("total_errors", 0))
    return CheckResult("zero-formula-errors", "pass" if errors == 0 else "fail", f"{errors} errors")


def check_all_formulas(report: Mapping | None) -> CheckResult:
    if not report:
        return CheckResult("no-pasted-model-values", "not_run", "no audit")
    findings = [finding for finding in report.get("findings", []) if finding.get("rule") == "MODEL_PASTED_VALUE"]
    return CheckResult("no-pasted-model-values", "pass" if not findings else "fail", f"{len(findings)} pasted")


def check_as_of(manifest: Mapping | None) -> CheckResult:
    if not manifest or "as_of_gate" not in manifest:
        return CheckResult("as-of-respected", "not_run", "no as-of gate")
    status = manifest["as_of_gate"].get("status")
    return CheckResult("as-of-respected", "pass" if status == "pass" else "fail", status or "")


def check_checks_tie(manifest: Mapping | None) -> CheckResult:
    gates = {gate["id"]: gate["status"] for gate in (manifest or {}).get("gates", [])}
    status = gates.get("checks-tie", "not_run")
    return CheckResult("checks-tie", "pass" if status == "pass" else status, status)


def check_number_consistency(report: Mapping | None) -> CheckResult:
    if report is None:
        return CheckResult("number-consistency", "not_run", "no report")
    issues = report.get("issues") or []
    return CheckResult("number-consistency", "pass" if not issues else "fail", f"{len(issues)} issues")


def check_native_chart(path: Path, expected: int = 1) -> CheckResult:
    """Native, editable charts in an xlsx or pptx package."""
    pattern = r"(?:xl|ppt)/charts/chart\d+\.xml$"
    try:
        with zipfile.ZipFile(path) as archive:
            charts = [name for name in archive.namelist() if re.match(pattern, name)]
    except (OSError, zipfile.BadZipFile) as exc:
        return CheckResult("native-charts", "fail", str(exc))
    return CheckResult("native-charts", "pass" if len(charts) >= expected else "fail", f"{len(charts)} charts")


CHECKS: dict[str, Callable[..., CheckResult]] = {
    "opens-without-repair": check_openable,
    "zero-formula-errors": check_no_formula_errors,
    "no-pasted-model-values": check_all_formulas,
    "as-of-respected": check_as_of,
    "checks-tie": check_checks_tie,
    "number-consistency": check_number_consistency,
    "native-charts": check_native_chart,
}


def grade_reference_answer(task: Mapping, scorecard: Mapping) -> dict:
    """A reference answer must pass every deterministic check to admit a task."""
    failures = [
        check["id"]
        for check in scorecard.get("deterministic_checks", [])
        if check.get("status") != "pass"
    ]
    return {"ok": not failures, "failures": failures}
