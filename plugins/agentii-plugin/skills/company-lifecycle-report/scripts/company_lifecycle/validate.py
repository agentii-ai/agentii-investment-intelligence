"""Validation gate: closed enum + required fields + source resolution + cross-checks (FR-013/FR-024/D15).

A failure stops the run (exit code 1) — no partial silent report.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from . import config
from .assemble import EVENT_FIELDS

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CJK_RE = re.compile(r"[一-鿿㐀-䶿]")

TOP_LEVEL_KEYS = [
    "company", "ticker", "cik", "listingType", "exchange", "window", "programs",
    "events", "trials", "as_of", "measures",
]
WINDOW_KEYS = ["ipo", "lastTrade", "close", "delist", "delistBasis", "source"]
PROGRAM_KEYS = ["id", "drug", "modality", "indication", "route", "application"]
PENDING_TYPES = {"missing_date", "source_conflict", "undisclosed_amount", "verification_scope"}
MEASURE_KEYS = ["listing_rel_day", "disclosure_lag", "stage_duration", "ma_duration"]


def validate_report(report: dict, pending: list[dict], ticker: str | None = None) -> list[str]:
    """Return a list of violation strings (empty = pass)."""
    violations: list[str] = []
    tk = ticker or report.get("ticker") or "?"

    for key in TOP_LEVEL_KEYS:
        if key not in report:
            violations.append(f"{tk}: missing top-level key {key}")

    if tk and report.get("ticker") and report["ticker"] != ticker:
        violations.append(f"{tk}: ticker mismatch ({report['ticker']} != {ticker})")
    if report.get("listingType") not in (*config.LISTING_TYPES, ""):
        violations.append(f"{tk}: listingType not in enum: {report.get('listingType')!r}")

    window = report.get("window") or {}
    for key in WINDOW_KEYS:
        if key not in window:
            violations.append(f"{tk}: window missing key {key}")
    for key in ("ipo", "lastTrade", "close", "delist"):
        val = window.get(key) or ""
        if val and not DATE_RE.match(val):
            violations.append(f"{tk}: window.{key} bad date {val!r}")

    for prog in report.get("programs") or []:
        for key in PROGRAM_KEYS:
            if key not in prog:
                violations.append(f"{tk}: program {prog.get('id')} missing key {key}")
        if not prog.get("id") or not prog.get("drug") or not prog.get("indication"):
            violations.append(f"{tk}: program missing id/drug/indication: {prog}")

    pending_event_ids = {p.get("event_id") for p in pending if p.get("event_id")}
    event_ids: set[str] = set()
    for ev in report.get("events") or []:
        eid = ev.get("id") or "?"
        if eid in event_ids:
            violations.append(f"{tk}: duplicate event id {eid}")
        event_ids.add(eid)
        for field in EVENT_FIELDS:
            if field not in ev:
                violations.append(f"{tk}: event {eid} missing field {field}")
        group = ev.get("group")
        code = ev.get("code")
        if group not in config.EVENT_CODES:
            violations.append(f"{tk}: event {eid} unknown group {group!r}")
        elif code not in config.EVENT_CODES[group]:
            violations.append(f"{tk}: event {eid} code {code!r} not in group {group} enum")
        for field in ("actual", "announcement", "target"):
            val = ev.get(field) or ""
            if val and not DATE_RE.match(val):
                violations.append(f"{tk}: event {eid} {field} bad date {val!r}")
        if not isinstance(ev.get("round"), int) or isinstance(ev.get("round"), bool):
            violations.append(f"{tk}: event {eid} round is not int: {ev.get('round')!r}")
        for field in ("netM", "cashM"):
            val = ev.get(field)
            if val is not None and (isinstance(val, bool) or not isinstance(val, (int, float))):
                violations.append(f"{tk}: event {eid} {field} not null-or-number: {val!r}")
        if not (ev.get("source") or "") and eid not in pending_event_ids:
            violations.append(f"{tk}: event {eid} has empty source and no pending item")
        for field in ("label", "note"):
            if CJK_RE.search(ev.get(field) or ""):
                violations.append(f"{tk}: event {eid} {field} contains CJK characters (FR-022)")

    for key in MEASURE_KEYS:
        if key not in (report.get("measures") or {}):
            violations.append(f"{tk}: measures missing key {key}")

    for p in pending:
        if p.get("type") not in PENDING_TYPES:
            violations.append(f"{tk}: pending item bad type {p.get('type')!r}")

    for trial in report.get("trials") or []:
        for key in ("nct_id", "phase", "status", "tickers"):
            if key not in trial:
                violations.append(f"{tk}: trial missing key {key}")
    return violations


def _read_pending_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def validate_artifacts(out_dir: str | Path, tickers: list[str]) -> dict[str, Any]:
    """Gate over the emitted artifacts (enum, required fields, source resolution, cross-checks)."""
    out = Path(out_dir)
    violations: list[str] = []
    checked_events = 0
    for ticker in tickers:
        tdir = out / ticker
        report_path = tdir / "report.json"
        if not report_path.is_file():
            violations.append(f"{ticker}: report.json missing")
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        pending = _read_pending_csv(tdir / "pending-verification.csv")
        violations.extend(validate_report(report, pending, ticker))
        checked_events += len(report.get("events") or [])
        for fname in ("report.html", "pipeline-matrix.csv", "events.csv", "pending-verification.csv", "template.json"):
            if not (tdir / fname).is_file():
                violations.append(f"{ticker}: artifact missing: {fname}")
    return {
        "gate": "pass" if not violations else "fail",
        "violations": violations,
        "checked_events": checked_events,
    }
