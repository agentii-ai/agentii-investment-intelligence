#!/usr/bin/env python3
"""company_lifecycle_validate.py — validate a per-company lifecycle JSON.

Spec 055 FR-B09 / T100: the closed event-code, stage and listingType enums come
from `contracts/company-event-codes.md`; an unknown value fails validation.

Public surface:
  load_enums()            -> (groups: {group: set(code)}, listing_types: set[str])
  ct_to_canonical(registry_code, phase=None) -> str | None
  validate_company_json(doc) -> list[str]   (empty list = valid)
  main(argv)              -> exit 0 valid / 1 invalid (prints the problems)

CT registry codes (`CT_POST` …) are mapped to the closed canonical enum (contracts/company-event-codes.md,
2026-12-28): the raw `CT_*` code belongs in `note`, never in `code`; phase-4 milestones use the phase-3
code family (`FPI3` / `END3` / `RESULT3`) with `phase_4` in `note`. Non-canonical reference codes
(`DATA`, `FDA_HISTORY`, `NEGOTIATE`, `PLAN`, …) are narrative notes only and never valid `events[].code`.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODES = ROOT / "contracts" / "company-event-codes.md"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
IDENTITY_FIELDS = ("company", "ticker", "cik", "listingType", "exchange")
EVENT_FIELDS = (
    "id", "group", "project", "stage", "code", "label", "phase", "actual",
    "actualText", "announcement", "timeET", "target", "round", "deal", "netM",
    "cashM", "note", "source",
)

# CT registry -> canonical mapping (contracts/company-event-codes.md, 2026-12-28).
# The original registry code is kept in `note`; `{phase}` is the trial phase digit.
CT_TO_CANONICAL = {
    "CT_POST": "DISC",
    "CT_START": "FPI{phase}",
    "CT_PRIMARY": "END{phase}",
    "CT_END": "END{phase}",
    "CT_RESULTS": "RESULT{phase}",
    "CT_STOP": "HOLD",
}
# Phase-4 registry milestones map to the phase-3 code family with `phase_4` in `note`.
PHASE_4_FAMILY = {"FPI3", "END3", "RESULT3"}
# Documented non-canonical reference bucket — narrative notes, never events[].code.
NON_CANONICAL_REFERENCE_CODES = {"DATA", "FDA_HISTORY", "NEGOTIATE", "PLAN", "CALL", "UPDATE"}


def ct_to_canonical(registry_code: str, phase: str | int | None = None) -> str | None:
    """Map a CT registry code (`CT_START`, …) to the closed canonical code.

    `{phase}` templates use the phase digit; phase 4 maps to the phase-3 family
    (`FPI3` / `END3` / `RESULT3`) — the note carries `phase_4`. Returns None when the
    code is unknown or a phase-dependent code has no valid phase digit (1/2/3/4).
    """
    tpl = CT_TO_CANONICAL.get(registry_code)
    if tpl is None:
        return None
    if "{phase}" not in tpl:
        return tpl
    digit = str(phase if phase is not None else "").strip()
    if digit not in ("1", "2", "3", "4"):
        return None
    if digit == "4":
        digit = "3"
    return tpl.format(phase=digit)


def load_enums(path: Path = CODES) -> tuple[dict[str, set[str]], set[str]]:
    """Parse the closed enums out of the contract markdown."""
    text = path.read_text(encoding="utf-8")
    groups: dict[str, set[str]] = {}
    for m in re.finditer(r"^### ([AQBCD]) — [^\n]*\n\n(.+)$", text, re.MULTILINE):
        groups[m.group(1)] = set(re.findall(r"`([A-Za-z0-9_]+)`", m.group(2)))
    lt = re.search(r"^### `listingType` enum\s*\n\n(.+)$", text, re.MULTILINE)
    listing = set(re.findall(r"`([A-Za-z0-9_-]+)`", lt.group(1))) if lt else set()
    return groups, listing


def _stage_ok(group: str, stage: str) -> bool:
    """Stage vocabulary: DD numbering / baseline for A; a fiscal-period label for
    Q; a transaction stage label (non-empty) for B/C/D."""
    if not isinstance(stage, str) or not stage.strip():
        return False
    if group == "Q":
        return bool(re.search(r"Q[1-4]|全年|FY|H[12]", stage))
    if group == "A":
        # DD numbering (single or range), or the baseline label (incl. the
        # source standard's Chinese label 基准)
        return bool(re.match(r"^(baseline|基准|(?:\d\.\d+(?:\s*[–\-/]\s*\d\.\d+)?))$", stage.strip()))
    return True


def validate_company_json(doc: object) -> list[str]:
    """Return a list of human-readable problems (empty = valid)."""
    groups, listing_types = load_enums()
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["document is not a JSON object"]
    for field in IDENTITY_FIELDS:
        if field not in doc:
            errors.append(f"missing identity field {field!r}")
    if not doc.get("company"):
        errors.append("company is empty")
    lt = doc.get("listingType", "")
    if lt and lt not in listing_types:
        errors.append(f"unknown listingType {lt!r}")
    for field in ("window", "programs", "events"):
        if field not in doc:
            errors.append(f"missing top-level field {field!r}")
    events = doc.get("events") or []
    if not isinstance(events, list):
        return errors + ["events is not a list"]
    seen: set[str] = set()
    for i, e in enumerate(events):
        if not isinstance(e, dict):
            errors.append(f"event[{i}] is not an object")
            continue
        eid = e.get("id") or f"[{i}]"
        if not e.get("id"):
            errors.append(f"event {eid}: missing id")
        elif e["id"] in seen:
            errors.append(f"event {eid}: duplicate id")
        seen.add(e.get("id", ""))
        g = e.get("group")
        if g not in groups:
            errors.append(f"event {eid}: unknown group {g!r}")
            continue
        code = e.get("code")
        if code not in groups[g]:
            if str(code) in CT_TO_CANONICAL:
                errors.append(
                    f"event {eid}: raw registry code {code!r} must be mapped to the canonical code "
                    f"(CT_* -> canonical mapping; original code kept in note)")
            elif str(code) in NON_CANONICAL_REFERENCE_CODES:
                errors.append(
                    f"event {eid}: non-canonical reference code {code!r} — keep it as a narrative note, "
                    f"never in events[].code")
            else:
                errors.append(f"event {eid}: code {code!r} not in group {g} enum")
        note = str(e.get("note") or "")
        if "phase_4" in note and code not in PHASE_4_FAMILY:
            errors.append(
                f"event {eid}: note carries phase_4 but code {code!r} is not a phase-3 family code "
                f"(FPI3 / END3 / RESULT3)")
        if not _stage_ok(g, e.get("stage", "")):
            errors.append(f"event {eid}: stage {e.get('stage')!r} invalid for group {g}")
        r = e.get("round")
        if r not in (None, 0, 1, 2):
            errors.append(f"event {eid}: round {r!r} not in 0/1/2")
        for f in ("actual", "announcement", "target"):
            v = e.get(f)
            if v and not DATE_RE.match(str(v)):
                errors.append(f"event {eid}: {f} {v!r} not YYYY-MM-DD")
        if e.get("actual") and e.get("actualText"):
            errors.append(f"event {eid}: both actual and actualText set")
    return errors


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    path = Path(argv[0]) if argv else None
    if path is None:
        print("usage: company_lifecycle_validate.py <company_lifecycle.json>", file=sys.stderr)
        return 2
    doc = json.loads(path.read_text(encoding="utf-8"))
    problems = validate_company_json(doc)
    if problems:
        for p in problems[:30]:
            print(p, file=sys.stderr)
        print(f"FAIL: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print(f"OK: {path} ({len(doc.get('events', []))} events) validates")
    return 0


if __name__ == "__main__":
    sys.exit(main())
