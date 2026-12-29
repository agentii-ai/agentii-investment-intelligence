"""A-group FDA-side nodes: `fda_approval_event` / `fda_calendar_event` (+ local pdufa copies).

- approvals → `APPROVAL` (or `CRL`) events at `decision_date`; repeated application numbers are separate
  decisions (supplements) — never collapsed by application number.
- calendar → PDUFA `target` rows (dedupe superseded copies by drug × target date) + decisions where the
  approval layer has no matching row; a calendar decision matching an approval row (ticker + date) is the same
  fact — one `APPROVAL` event, the calendar contributes the target/note.
- local `silver/pdufa_calendar/{TICKER}` rows add targets the Neon table lacks (deduped by drug × date).
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable

from . import config
from .programs import normalize_drug


def _drug_head(description: str) -> str:
    desc = (description or "").strip()
    head = desc.split("(")[0].split("—")[0].strip()
    return head


def _pretty_drug(description: str) -> str:
    head = _drug_head(description)
    if not head:
        return ""
    return head.title() if head.isupper() else head


def _app_label(app_no: str | None) -> str:
    s = (app_no or "").strip()
    m = re.match(r"^([A-Za-z]+)\s*(\d+)$", s)
    return f"{m.group(1).upper()} {m.group(2)}" if m else s


def _approval_code(row: dict) -> str | None:
    dt = (row.get("decision_type") or "").lower()
    oc = (row.get("outcome") or "").lower()
    if "crl" in dt or oc in ("crl", "complete_response_letter"):
        return "CRL"
    if dt in ("approval", "approved") or oc in ("approved", "approval"):
        return "APPROVAL"
    return None


def derive_fda_events(
    ticker: str,
    approval_rows: list[dict],
    calendar_rows: list[dict],
    local_pdufa: list[dict] | None = None,
    program_by_drug: Callable[[str], str] | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    events: list[dict] = []
    gaps: list[dict] = []
    pending: list[dict] = []

    approval_dates: set[tuple[str, str]] = set()
    seen_app_keys: set[tuple] = set()

    for row in sorted(approval_rows or [], key=lambda r: (r.get("decision_date") or "", r.get("application_number") or "")):
        code = _approval_code(row)
        if code is None:
            gaps.append({"kind": "fda_unknown_decision_type", "ticker": ticker,
                         "detail": str(row.get("decision_type"))})
            continue
        decision_date = row.get("decision_date") or ""
        if not decision_date:
            gaps.append({"kind": "fda_missing_decision_date", "ticker": ticker,
                         "detail": row.get("application_number") or ""})
            continue
        app_no = row.get("application_number") or ""
        submission = row.get("submission_number")
        app_label = _app_label(app_no)
        drug_key, _ = normalize_drug(_drug_head(row.get("description") or ""))
        project = program_by_drug(drug_key) if program_by_drug and drug_key else ""
        source_doc = row.get("source_document") or ""
        source = source_doc
        if source_doc and not os.path.exists(source_doc):
            pending.append({
                "type": "verification_scope", "ticker": ticker, "field": "source",
                "detail": f"FDA approval source document not found locally: {source_doc} ({app_label})",
            })
            source = ""
        elif not source_doc:
            pending.append({
                "type": "verification_scope", "ticker": ticker, "field": "source",
                "detail": f"FDA approval {app_label} has no source_document ({app_label})",
            })
        supplement = submission == ""
        note_parts = [f"{row.get('decision_type') or 'decision'}", app_label]
        if supplement:
            note_parts.append("supplement")
        if row.get("designations"):
            note_parts.append("designations: " + ", ".join(str(d) for d in row.get("designations")))
        approval_dates.add((ticker, decision_date))
        event = {
            "group": "A",
            "project": project,
            "stage": config.FD_STAGE_APPROVAL if code == "APPROVAL" else config.FD_STAGE_CRL,
            "code": code,
            "label": (f"{_pretty_drug(row.get('description') or '')} — FDA approval"
                      if code == "APPROVAL" else
                      f"{_pretty_drug(row.get('description') or '')} — Complete Response Letter")
                     + (f" ({app_label})" if app_label else ""),
            "phase": "",
            "actual": decision_date,
            "actualText": "",
            "announcement": decision_date,
            "timeET": "",
            "target": "",
            "round": 0,
            "deal": "",
            "netM": None,
            "cashM": None,
            "note": "; ".join(note_parts),
            "source": source,
            "evidence": {
                "source_kind": "fda_event",
                "field": "decision_date",
                "value": decision_date,
                "locator": source_doc or f"pipeline.fda_approval_event:{app_no}",
            },
            "_ticker": ticker,
            "_calendar_note": "",
        }
        key = (app_no, decision_date, code, submission)
        if key in seen_app_keys:
            continue
        seen_app_keys.add(key)
        events.append(event)
        if program_by_drug and drug_key and not project:
            gaps.append({"kind": "fda_unlinked", "ticker": ticker,
                         "detail": f"{app_label} drug={drug_key} has no program link"})

    # ---- calendar rows: targets + unmatched decisions ----------------------
    seen_targets: set[tuple[str, str]] = set()
    seen_period: set[tuple[str, str]] = set()
    for row in calendar_rows or []:
        drug = (row.get("drug_name") or "").strip()
        dkey, _ = normalize_drug(drug)
        target_date = row.get("pdufa_target_date") or ""
        period = row.get("pdufa_period") or ""
        status = row.get("status") or ""
        acc = row.get("source_accession") or ""
        source = f"sec-accession:{acc}" if acc else "pipeline.fda_calendar_event"
        project = program_by_drug(dkey) if program_by_drug and dkey else ""
        no_adcom = bool(row.get("no_adcom_signal"))
        if target_date:
            key = (dkey or drug.lower(), target_date)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            note_parts = [f"PDUFA target ({status or 'calendar'})"]
            if no_adcom:
                note_parts.append("no_adcom")
            if row.get("no_adcom_coverage_ok"):
                note_parts.append("no_adcom_coverage_ok")
            if acc:
                note_parts.append(f"acc {acc}")
            events.append({
                "group": "A", "project": project, "stage": config.FD_STAGE_TARGET,
                "code": "APPROVAL",
                "label": f"{drug or 'Drug'} — PDUFA target date",
                "phase": "", "actual": "", "actualText": "", "announcement": "",
                "timeET": "", "target": target_date, "round": 0, "deal": "",
                "netM": None, "cashM": None, "note": "; ".join(note_parts),
                "source": source,
                "evidence": {"source_kind": "fda_event", "field": "pdufa_target_date",
                             "value": target_date, "locator": source},
                "_ticker": ticker, "_calendar_note": "",
            })
        elif period:
            key = (dkey or drug.lower(), period)
            if key in seen_period:
                continue
            seen_period.add(key)
            events.append({
                "group": "A", "project": project, "stage": config.FD_STAGE_TARGET,
                "code": "APPROVAL",
                "label": f"{drug or 'Drug'} — PDUFA period target",
                "phase": "", "actual": "", "actualText": period, "announcement": "",
                "timeET": "", "target": "", "round": 0, "deal": "",
                "netM": None, "cashM": None,
                "note": f"PDUFA period ({status or 'calendar'})",
                "source": source,
                "evidence": {"source_kind": "fda_event", "field": "pdufa_period",
                             "value": period, "locator": source},
                "_ticker": ticker, "_calendar_note": "",
            })
        decision_date = row.get("decision_date") or ""
        if decision_date:
            code = "APPROVAL" if (row.get("outcome") or "").lower() in ("approved", "approval") else "CRL"
            if (ticker, decision_date) in approval_dates:
                # same fact as an approval row: fold the calendar note into the approval event
                for ev in events:
                    if ev["_ticker"] == ticker and ev.get("actual") == decision_date and ev["code"] in ("APPROVAL", "CRL"):
                        extra = "calendar decision matches approval row"
                        if no_adcom:
                            extra += "; no_adcom"
                        if target_date:
                            extra += f"; target {target_date}"
                        existing = ev.get("note") or ""
                        if extra not in existing:  # superseded duplicates collapse — fold the note once
                            ev["note"] = f"{existing}; {extra}" if existing else extra
                        break
                continue
            # a calendar decision with no approval row → emit a decision event
            events.append({
                "group": "A", "project": project, "stage": config.FD_STAGE_APPROVAL,
                "code": code,
                "label": f"{drug or 'Drug'} — FDA decision (calendar)",
                "phase": "", "actual": decision_date, "actualText": "",
                "announcement": decision_date, "timeET": "", "target": "", "round": 0,
                "deal": "", "netM": None, "cashM": None,
                "note": f"calendar decision ({status or 'calendar'})",
                "source": source,
                "evidence": {"source_kind": "fda_event", "field": "decision_date",
                             "value": decision_date, "locator": source},
                "_ticker": ticker, "_calendar_note": "",
            })

    # ---- local pdufa_calendar copies: add targets Neon lacks ----------------
    for row in local_pdufa or []:
        drug = (row.get("drug_name") or "").strip()
        dkey, _ = normalize_drug(drug)
        target_date = row.get("pdufa_target_date") or ""
        file_name = row.get("source_file") or ""
        if target_date:
            key = (dkey or drug.lower(), target_date)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            project = program_by_drug(dkey) if program_by_drug and dkey else ""
            events.append({
                "group": "A", "project": project, "stage": config.FD_STAGE_TARGET,
                "code": "APPROVAL",
                "label": f"{drug or 'Drug'} — PDUFA target date (local copy)",
                "phase": "", "actual": "", "actualText": "", "announcement": "",
                "timeET": "", "target": target_date, "round": 0, "deal": "",
                "netM": None, "cashM": None,
                "note": f"PDUFA target from local pdufa_calendar copy: {file_name}",
                "source": f"local:silver/pdufa_calendar/{ticker}/{file_name}",
                "evidence": {"source_kind": "filing", "field": "pdufa_target_date",
                             "value": target_date, "locator": file_name},
                "_ticker": ticker, "_calendar_note": "",
            })

    return {"events": events, "gaps": gaps, "pending": pending}
