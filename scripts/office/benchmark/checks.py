"""Deterministic benchmark checks (FR-147).

Checks are file-level and reproducible: they never call a model. A task's reference
answer must pass 100% of its checks before the task is admitted to the suite.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence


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


DECK_GATES = (
    "structure",
    "deck-argument",
    "source",
    "design-conformance",
    "visual-render",
    "number-consistency",
    "traceability",
)
PITCH_DECK_GATES = ("pitch-skeleton", "pitch-argument", "pitch-rubric")


def workbook_checklist(
    path: Path,
    *,
    audit: Mapping | None = None,
    recalc: Mapping | None = None,
    manifest: Mapping | None = None,
    native_chart: bool = False,
) -> list[CheckResult]:
    """The one workbook check set used by reference runs and agent scoring."""
    audit = audit or {}
    checks = [check_openable(path, "xlsx")]
    if recalc is not None:
        checks.append(check_no_formula_errors(recalc))
    else:
        errors = list(audit.get("recalc_errors") or [])
        checks.append(
            CheckResult(
                "zero-formula-errors",
                "pass" if not errors else "fail",
                f"{len(errors)} errors",
            )
        )
    critical = int((audit.get("summary") or {}).get("critical", 0))
    checks.append(
        CheckResult(
            "no-critical-audit-findings",
            "pass" if critical == 0 else "fail",
            f"{critical} critical",
        )
    )
    checks.append(check_all_formulas(audit))
    if manifest is not None:
        checks.extend([check_checks_tie(manifest), check_as_of(manifest)])
    if native_chart:
        checks.append(check_native_chart(path))
    return checks


def deck_checklist(
    path: Path,
    *,
    gates: Mapping | None = None,
    as_of: bool | None = None,
    native_chart: bool = False,
    pitch: bool = False,
) -> list[CheckResult]:
    """The one deck check set used by reference runs and agent scoring."""
    gates = gates or {}
    checks = [check_openable(path, "pptx")]
    gate_ids = DECK_GATES + (PITCH_DECK_GATES if pitch else ())
    for gate in gate_ids:
        status = str(gates.get(gate, "fail"))
        checks.append(
            CheckResult(gate, "pass" if status == "pass" else status, f"deck gate {gate}={status}")
        )
    if as_of is not None:
        checks.append(
            CheckResult(
                "as-of-respected",
                "pass" if as_of else "fail",
                "deck spec cutoff is on or before the task cutoff",
            )
        )
    if native_chart:
        checks.append(check_native_chart(path))
    return checks


def suffixed(checks: Sequence[CheckResult], both: bool, suffix: str) -> list[dict]:
    """Keep ids unique when one task delivers both a workbook and a deck."""
    entries = [check.to_dict() for check in checks]
    if not both:
        return entries
    return [{**entry, "id": f"{entry['id']}-{suffix}"} for entry in entries]
