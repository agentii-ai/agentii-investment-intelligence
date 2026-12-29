"""Assembly: CompanyEvent rows, identity/window, trials inventory, pipeline matrix, computed measures,
pending-verification items (FR-010–FR-019, FR-024)."""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any

from . import config

EVENT_FIELDS = [
    "id", "group", "project", "stage", "code", "label", "phase", "actual", "actualText",
    "announcement", "timeET", "target", "round", "deal", "netM", "cashM", "note", "source",
]


def _date(s: str | None) -> _dt.date | None:
    if not s:
        return None
    try:
        return _dt.date.fromisoformat(s[:10])
    except ValueError:
        return None


def _days_between(a: str | None, b: str | None) -> int | None:
    da, db = _date(a), _date(b)
    if da is None or db is None:
        return None
    return (db - da).days


# --------------------------------------------------------------------------- events finalization

def _event_defaults(ev: dict) -> dict:
    out = {k: ev.get(k) for k in EVENT_FIELDS if k != "id"}
    out.setdefault("actualText", "")
    for k in ("project", "stage", "label", "phase", "actual", "actualText", "announcement",
              "timeET", "target", "deal", "note", "source", "group", "code"):
        if out.get(k) is None:
            out[k] = ""
    if out.get("round") is None:
        out["round"] = 0
    out.setdefault("netM", None)
    out.setdefault("cashM", None)
    if "evidence" in ev and ev["evidence"] is not None:
        out["evidence"] = ev["evidence"]
    return out


def finalize_events(raw_events: list[dict], ticker: str) -> list[dict]:
    """Filter to the ticker, dedupe, sort deterministically and assign `E001…` ids."""
    rows = [dict(e) for e in raw_events if e.get("_ticker", ticker) == ticker]
    # dedupe: exact same fact tuple (keep the first; merge notes)
    seen: dict[tuple, dict] = {}
    for ev in rows:
        key = (
            ev.get("group"), ev.get("code"), ev.get("actual") or "", ev.get("announcement") or "",
            ev.get("target") or "", ev.get("label") or "", ev.get("source") or "",
            ev.get("project") or "", ev.get("stage") or "",
        )
        if key in seen:
            prev = seen[key]
            if ev.get("note") and ev.get("note") not in (prev.get("note") or ""):
                prev["note"] = ((prev.get("note") or "") + "; " + ev["note"]).strip("; ")
            continue
        seen[key] = ev
    rows = list(seen.values())
    rows.sort(key=lambda e: (
        e.get("announcement") or "9999", e.get("actual") or "", e.get("group") or "",
        e.get("code") or "", e.get("label") or "", e.get("source") or "",
        e.get("target") or "", e.get("project") or "",
    ))
    out = []
    for i, ev in enumerate(rows, start=1):
        clean = _event_defaults(ev)
        clean["id"] = f"E{i:03d}"
        for k in list(clean):
            if k.startswith("_"):
                del clean[k]
        out.append({k: clean[k] for k in [*EVENT_FIELDS, *(["evidence"] if "evidence" in clean else [])]})
    return out


# --------------------------------------------------------------------------- window / identity

def build_identity(profiles_row: dict | None, gold_row: dict | None,
                   identity_row: dict | None) -> tuple[dict, list[dict]]:
    pending: list[dict] = []
    profiles_row = profiles_row or {}
    gold_row = gold_row or {}
    identity_row = identity_row or {}
    ticker = profiles_row.get("ticker") or gold_row.get("ticker") or ""
    company = profiles_row.get("company_name") or gold_row.get("company_name") or ""
    cik = profiles_row.get("cik") or gold_row.get("cik") or ""
    exchange = profiles_row.get("exchange") or gold_row.get("exchange") or ""
    if identity_row and identity_row.get("issuer_cik") and cik and identity_row["issuer_cik"] != cik:
        pending.append({"type": "source_conflict", "ticker": ticker, "field": "cik",
                        "detail": f"company_profiles.cik={cik} vs gold.v_issuer_identity.issuer_cik={identity_row['issuer_cik']}"})
    listing_type = "IPO" if profiles_row.get("ipo_date") else ""
    block = {
        "company": company,
        "ticker": ticker,
        "cik": str(cik) if cik else "",
        "listingType": listing_type,
        "exchange": exchange,
    }
    return block, pending


def build_window(ticker: str, as_of: str, events: list[dict], profiles_row: dict | None,
                 gold_row: dict | None, docs: list[dict]) -> tuple[dict, list[dict]]:
    profiles_row = profiles_row or {}
    gold_row = gold_row or {}
    pending: list[dict] = []
    ipo = (profiles_row.get("ipo_date") or "")[:10]
    market_status = (gold_row.get("market_status") or "").lower()
    sources = []
    if ipo:
        sources.append("pipeline.company_profiles.ipo_date")
    if market_status:
        sources.append(f"gold.companies.market_status={market_status}")

    def ev_date(group: str, code: str) -> str:
        for ev in events:
            if ev.get("group") == group and ev.get("code") == code:
                return ev.get("actual") or ev.get("announcement") or ""
        return ""

    ma_ann = ev_date("D", "MA_ANN")
    close = ev_date("D", "MA_CLOSE")
    last_trade = ev_date("D", "LAST")
    delist_event = ev_date("D", "DELIST")
    form25 = ev_date("D", "FORM25")

    delist_8k = ""
    for doc in sorted(docs, key=lambda d: (d.get("filing_date") or ""), reverse=True):
        labels = doc.get("secondary_labels") or []
        fdate = (doc.get("filing_date") or "")[:10]
        if "delisting_3_01" in labels and fdate:
            # ignore stale delisting notices filed before a later acquisition (e.g. an old
            # Nasdaq compliance notice) when a merger announcement exists
            if ma_ann and fdate < ma_ann:
                continue
            delist_8k = fdate
            break

    delist = delist_event or delist_8k
    delist_basis = ""
    if delist_8k:
        delist_basis = f"8-K Item 3.01 delisting notice filed {delist_8k}"
        sources.append(f"src_documents 8-K delisting_3_01 ({delist_8k})")
    elif form25:
        delist_basis = f"Form 25 referenced in 8-K text dated {form25}; effective date not stated in platform data"
        sources.append(f"8-K text Form 25 ({form25})")
    if ma_ann:
        sources.append("8-K asset_transaction_2_01")
    if close:
        sources.append("8-K merger completion text")
    if last_trade:
        sources.append("8-K last trading day text")

    if market_status == "active":
        # active companies: window ends at as_of; boundaries do not exist -> coverage_gap/pending
        pending.append({"type": "verification_scope", "ticker": ticker, "field": "window",
                        "detail": f"company is active as of {as_of}; acquisition/close/delisting boundaries do not exist"})
        sources.append(f"window end = as_of {as_of}")
    else:
        if not close:
            pending.append({"type": "missing_date", "ticker": ticker, "field": "close",
                            "detail": "acquisition close date not derivable from available filing text"})
        if not last_trade:
            pending.append({"type": "missing_date", "ticker": ticker, "field": "lastTrade",
                            "detail": "last trading day not disclosed in the available filing text"})
        if not delist:
            pending.append({"type": "missing_date", "ticker": ticker, "field": "delist",
                            "detail": "delist date not derivable (no Form 25 filing in the platform data)"})

    window = {
        "ipo": ipo,
        "lastTrade": last_trade if market_status != "active" else "",
        "close": close if market_status != "active" else "",
        "delist": delist if market_status != "active" else "",
        "delistBasis": delist_basis if market_status != "active" else "",
        "source": "; ".join(dict.fromkeys(sources)),
    }
    return window, pending


# --------------------------------------------------------------------------- trials inventory

def build_trials_inventory(trials: list[dict]) -> list[dict]:
    out = []
    for trial in sorted(trials, key=lambda t: t.get("nct_id", "")):
        entity = trial.get("entity") or {}
        versions = trial.get("versions") or []
        latest = (versions[-1].get("data") if versions else {}) or {}
        out.append({
            "nct_id": trial.get("nct_id") or entity.get("nct_id") or "",
            "acronym": latest.get("acronym") or "",
            "title": latest.get("brief_title") or latest.get("official_title") or "",
            "phase": latest.get("phase") or (latest.get("phases") or [None])[0] or "",
            "status": latest.get("overall_status") or "",
            "first_posted": entity.get("first_posted") or latest.get("first_posted") or "",
            "start_date": latest.get("start_date") or "",
            "primary_completion_date": latest.get("primary_completion_date") or "",
            "completion_date": latest.get("completion_date") or "",
            "enrollment": latest.get("enrollment_count"),
            "drug_names": list(latest.get("drug_names") or []),
            "conditions": list(latest.get("conditions") or []),
            "has_results": bool(latest.get("has_results") or latest.get("has_results_posted")),
            "why_stopped": entity.get("why_stopped") or latest.get("why_stopped") or None,
            "version_count": entity.get("version_count") or len(versions),
            "tickers": list(entity.get("tickers") or trial.get("tickers") or []),
        })
    return out


# --------------------------------------------------------------------------- pipeline matrix

def _phase_rank(phase: str | None) -> int:
    return {"phase_1": 1, "early_phase_1": 1, "phase_2": 2, "phase_3": 3, "phase_4": 4}.get(phase or "", 0)


def build_pipeline_matrix(
    programs: list[dict],
    trials: list[dict],
    trial_program: dict[str, str],
    events: list[dict],
    window: dict,
    as_of: str,
    market_status: str,
) -> list[dict]:
    """FR-017: per program, the state at the four cross-sections with FDA decisions and flags."""
    # cross-section definitions
    sections: list[dict] = []
    day1 = window.get("ipo") or as_of
    sections.append({"key": "day1", "label": "Day 1", "date": day1})
    if market_status == "active":
        sections.append({"key": "as_of", "label": "As of", "date": as_of})
        for key, label in (("acquisition_announcement", "Acquisition announcement"),
                           ("close", "Close"), ("delisting", "Delisting")):
            sections.append({"key": key, "label": label, "date": "", "coverage_gap": True})
    else:
        ma_ann = next((e.get("actual") or e.get("announcement") for e in events
                       if e.get("group") == "D" and e.get("code") == "MA_ANN"), "")
        sections.append({"key": "acquisition_announcement", "label": "Acquisition announcement",
                         "date": ma_ann or "", **({"coverage_gap": True} if not ma_ann else {})})
        close = window.get("close") or ""
        sections.append({"key": "close", "label": "Close", "date": close,
                         **({"coverage_gap": True} if not close else {})})
        delist = window.get("delist") or ""
        sections.append({"key": "delisting", "label": "Delisting", "date": delist,
                         **({"coverage_gap": True} if not delist else {})})

    trials_by_program: dict[str, list[dict]] = {}
    for trial in trials:
        val = trial_program.get(trial.get("nct_id"), "")
        pids = [val] if isinstance(val, str) else list(val or [])
        for pid in pids:
            if pid:
                trials_by_program.setdefault(pid, []).append(trial)

    def trial_state_at(trial: dict, date_s: str) -> tuple[str, str]:
        """(phase value, status) of the trial at a date: latest version with version_date <= date."""
        best = None
        for v in trial.get("versions") or []:
            vd = v.get("version_date") or ""
            if vd and vd <= date_s:
                best = v
        if best is None:
            return "", "not started"
        data = best.get("data") or {}
        phase = data.get("phase") or ((data.get("phases") or [None])[0])
        return phase or "", data.get("overall_status") or ""

    matrix: list[dict] = []
    for program in programs:
        pid = program["id"]
        linked = trials_by_program.get(pid, [])
        cells = []
        for sec in sections:
            cell = {"key": sec["key"], "label": sec["label"], "date": sec.get("date", "")}
            if sec.get("coverage_gap"):
                cell["coverage_gap"] = True
                cell["state"] = "coverage_gap"
                cell["flags"] = ["insufficient public disclosure"]
                cell["decisions"] = []
                cells.append(cell)
                continue
            date_s = sec["date"] or as_of
            states = []
            flags: list[str] = []
            any_version = False
            terminated = False
            for trial in linked:
                phase, status = trial_state_at(trial, date_s)
                if status == "not started" and not phase:
                    continue
                any_version = True
                states.append(phase)
                if status in ("terminated", "withdrawn", "suspended"):
                    terminated = True
            best_phase = max((_phase_rank(p) for p in states), default=0)
            phase_value = next((p for p in states if _phase_rank(p) == best_phase and best_phase > 0), "")
            phase_label = {
                "phase_1": "Phase 1", "early_phase_1": "Phase 1", "phase_2": "Phase 2",
                "phase_3": "Phase 3", "phase_4": "Phase 4",
            }.get(phase_value, "No trial")
            decisions = []
            for ev in events:
                if (ev.get("group") != "A" or ev.get("project") != pid
                        or ev.get("code") not in ("APPROVAL", "CRL")
                        or not ev.get("actual") or ev["actual"] > date_s):
                    continue
                app_m = re.search(r"(?:NDA|BLA)\s?\d+", ev.get("note") or "")
                app = app_m.group(0) if app_m else ""
                if app and not re.match(r"^(?:NDA|BLA) ", app):
                    app = re.sub(r"^(NDA|BLA)", r"\1 ", app)
                decisions.append({"application": app, "date": ev.get("actual") or "",
                                  "outcome": ev.get("code")})
            if not any_version:
                flags.append("insufficient public disclosure")
            if terminated:
                flags.append("terminated")
            approved = any(d["outcome"] == "APPROVAL" for d in decisions)
            if not approved:
                flags.append("not approved")
            cell["state"] = phase_label
            cell["flags"] = flags
            cell["decisions"] = decisions
            cells.append(cell)
        matrix.append({
            "program": pid,
            "drug": program.get("drug", ""),
            "indication": program.get("indication", ""),
            "route": program.get("route", ""),
            "application": program.get("application", ""),
            "cross_sections": cells,
        })
    return matrix


# --------------------------------------------------------------------------- measures

def compute_measures(events: list[dict], window: dict) -> dict:
    ipo = window.get("ipo") or ""
    listing_rel_day: dict[str, int] = {}
    disclosure_lag: dict[str, int] = {}
    for ev in events:
        eff = ev.get("actual") or ev.get("announcement") or ""
        delta = _days_between(ipo, eff) if ipo and eff else None
        if delta is not None:
            listing_rel_day[ev["id"]] = delta + 1
        lag = _days_between(ev.get("actual"), ev.get("announcement")) if ev.get("actual") and ev.get("announcement") else None
        if lag is not None:
            disclosure_lag[ev["id"]] = lag

    # stage duration: consecutive A-group pipeline events with actual dates, per program
    stage_duration: list[list[Any]] = []
    by_project: dict[str, list[dict]] = {}
    for ev in events:
        if ev.get("group") == "A" and ev.get("actual") and ev.get("project"):
            by_project.setdefault(ev["project"], []).append(ev)
    for pid in sorted(by_project):
        seq = sorted(by_project[pid], key=lambda e: (e["actual"], e["id"]))
        for prev, nxt in zip(seq, seq[1:]):
            days = _days_between(prev["actual"], nxt["actual"])
            if days is not None and days >= 0:
                stage_duration.append([prev["id"], nxt["id"], days])

    ma_ann = next((e.get("actual") or e.get("announcement") for e in events
                   if e.get("group") == "D" and e.get("code") == "MA_ANN"), "")
    close = window.get("close") or ""
    ma_duration = _days_between(ma_ann, close) if ma_ann and close else None

    return {
        "listing_rel_day": listing_rel_day,
        "disclosure_lag": disclosure_lag,
        "stage_duration": stage_duration,
        "ma_duration": ma_duration,
    }


# --------------------------------------------------------------------------- pending items

def build_pending(
    ticker: str,
    *,
    events: list[dict],
    q_pending: list[dict],
    fda_pending: list[dict],
    extraction_pending: list[dict],
    window_pending: list[dict],
    identity_pending: list[dict],
    ambiguous_trials: list[str],
) -> list[dict]:
    pending: list[dict] = []
    seen: set[tuple] = set()

    def _link_source_pending(items: list[dict]) -> list[dict]:
        out = []
        for item in items:
            if item.get("event_id") or item.get("field") != "source":
                out.append(item)
                continue
            detail = item.get("detail") or ""
            m = re.search(r"\((?:NDA|BLA) \d+\)", detail)
            token = m.group(0) if m else ""
            linked = None
            for ev in events:
                if not ev.get("source") and (not token or token in (ev.get("label") or "")):
                    linked = dict(item)
                    linked["event_id"] = ev["id"]
                    break
            out.append(linked or item)
        return out

    def add(item: dict) -> None:
        norm = {
            "type": item.get("type") or "verification_scope",
            "ticker": item.get("ticker") or ticker,
            "event_id": item.get("event_id") or "",
            "field": item.get("field") or "",
            "detail": item.get("detail") or "",
        }
        key = (norm["type"], norm["ticker"], norm["event_id"], norm["field"], norm["detail"])
        if key in seen:
            return
        seen.add(key)
        pending.append(norm)

    # CT events with a blank announcement -> missing_date pending, linked to the event id
    for ev in events:
        ev_kind = ((ev.get("evidence") or {}).get("source_kind") or "")
        if ev_kind == "ct_silver_v2" and ev.get("actual") and not ev.get("announcement"):
            add({"type": "missing_date", "ticker": ticker, "event_id": ev["id"],
                 "field": "announcement",
                 "detail": f"no registry version date before {ev['actual']}; announcement unknown"})
        # undisclosed amounts are never zero -> pending
        if ev.get("group") == "B" and ev.get("code") == "CLOSE" and ev.get("netM") is None:
            add({"type": "undisclosed_amount", "ticker": ticker, "event_id": ev["id"],
                 "field": "netM", "detail": "net proceeds not disclosed in the extracted quote"})
        if ev.get("group") == "C" and ev.get("code") in ("CASH", "EARN") and ev.get("cashM") is None:
            add({"type": "undisclosed_amount", "ticker": ticker, "event_id": ev["id"],
                 "field": "cashM", "detail": "cash amount not disclosed in the extracted quote"})

    for item in [*q_pending, *_link_source_pending(fda_pending), *extraction_pending,
                 *window_pending, *identity_pending]:
        add(item)
    for nct in ambiguous_trials:
        add({"type": "verification_scope", "ticker": ticker, "field": "project",
             "detail": f"trial {nct} matched multiple drug candidates; program attribution ambiguous"})

    pending.sort(key=lambda p: (p["type"], p["ticker"], p["event_id"], p["field"], p["detail"]))
    return pending


# --------------------------------------------------------------------------- report assembly

def assemble_report(
    ticker: str,
    *,
    as_of: str,
    identity: dict,
    window: dict,
    programs: list[dict],
    events: list[dict],
    trials_inventory: list[dict],
    pipeline_matrix: list[dict],
    measures: dict,
) -> dict:
    report = {
        "company": identity.get("company", ""),
        "ticker": identity.get("ticker", ticker),
        "cik": identity.get("cik", ""),
        "listingType": identity.get("listingType", ""),
        "exchange": identity.get("exchange", ""),
        "as_of": as_of,
        "window": window,
        "programs": programs,
        "events": events,
        "trials": trials_inventory,
        "pipeline_matrix": pipeline_matrix,
        "measures": measures,
    }
    return report
