"""Shared report view model (schema `agentii-company-lifecycle-view/1`).

One deterministic derived data model built from a company `report.json` + `pending` list, shared by all
companies rendering the 055-owned shared HTML template (assets/templates/report.{html,css,js}). The HTML
renderer does no derivation of its own: every chart, card, timeline, Gantt row and progress bar consumes
this model. Documented in contracts/company-lifecycle-view-model.md.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
from collections import Counter
from typing import Any

SCHEMA = "agentii-company-lifecycle-view/1"
AXIS_START = "2022-01-01"  # SEC filing text coverage starts 2022-01-01

GROUPS = ["A", "Q", "B", "C", "D"]
GROUP_META = {
    "A": {"label": "Pipeline R&D & approval", "short": "Pipeline", "color": "#0e7d7a",
          "desc": "Clinical-trial registry milestones, FDA decisions, targets and disclosure nodes."},
    "Q": {"label": "Periodic disclosure", "short": "Disclosure", "color": "#2f6fd0",
          "desc": "10-Q / 10-K filings and earnings disclosures, one row per disclosure date."},
    "B": {"label": "Refinancing", "short": "Refinancing", "color": "#2e8f5b",
          "desc": "Equity offerings, private placements, ATM programmes and offering terms."},
    "C": {"label": "Business development", "short": "BD", "color": "#c07a1c",
          "desc": "Licences, collaborations, milestones and cash received."},
    "D": {"label": "M&A & exit", "short": "M&A", "color": "#7b4bb7",
          "desc": "Merger agreement, shareholder vote, closing, Form 25 and delisting."},
}
STAGE_LABELS = ["Preclinical", "Phase 1", "Phase 2", "Phase 3", "Filed / approved"]
PHASE_IDX = {"Phase 1": 1, "Phase 2": 2, "Phase 3": 3, "Phase 4": 3}
PHASE_SHORT = {"phase_1": "Ph 1", "early_phase_1": "Ph 1", "phase_2": "Ph 2",
               "phase_3": "Ph 3", "phase_4": "Ph 4"}
LEGEND_GANTT = [
    {"cls": "mk-d", "label": "DISC (registration)"},
    {"cls": "mk-f", "label": "FPI (start)"},
    {"cls": "mk-e", "label": "END (completion)"},
    {"cls": "mk-r", "label": "RESULT"},
    {"cls": "mk-h", "label": "HOLD (stop)"},
    {"cls": "gbar-key", "label": "trial bar: start → completion (color = phase: Ph1 light → Ph4 gold)"},
]
PHASE_CLASS = {"phase_1": "ph1", "early_phase_1": "ph1", "phase_2": "ph2",
               "phase_3": "ph3", "phase_4": "ph4"}
LEGEND_PROGRESS = [
    {"cls": "pstep on", "label": "stage reached"},
    {"cls": "pstep", "label": "stage ahead"},
    {"cls": "pmark", "label": "milestone tick (A-group)"},
    {"cls": "pdot", "label": "milestone date (CT timeline)"},
]
LINKS = [
    {"href": "report.json", "label": "report.json"},
    {"href": "template.json", "label": "blank template"},
    {"href": "../findings/validation-report.md", "label": "validation-report.md"},
    {"href": "../findings/coverage-matrix.csv", "label": "coverage-matrix.csv"},
    {"href": "../findings/crxn-benchmark.csv", "label": "crxn-benchmark.csv"},
]


def _date(value: Any) -> _dt.date | None:
    text = str(value or "")[:10]
    if not text:
        return None
    try:
        return _dt.date.fromisoformat(text)
    except ValueError:
        return None


def _pct(day: _dt.date | None, start: _dt.date | None, end: _dt.date | None) -> float:
    if not day or not start or not end or end <= start:
        return 0.0
    val = (day - start).days / (end - start).days * 100.0
    return round(max(0.0, min(100.0, val)), 2)


def _axis_bounds(window: dict, events: list[dict], trials: list[dict], as_of: str) -> tuple[_dt.date, _dt.date]:
    """Shared chart axis: 2022-01-01 → as_of (SEC filing text starts 2022-01-01; as_of is the only date anchor)."""
    end = _date(as_of)
    if end is None:
        candidates: list[_dt.date] = []
        for value in (window.get("ipo"),):
            day = _date(value)
            if day:
                candidates.append(day)
        for ev in events:
            day = _date(ev.get("announcement") or ev.get("actual"))
            if day:
                candidates.append(day)
        for tr in trials:
            day = _date(tr.get("start_date") or tr.get("first_posted"))
            if day:
                candidates.append(day)
        end = max(candidates) if candidates else _dt.date.today()
    fixed_start = _dt.date.fromisoformat(AXIS_START)
    start = fixed_start if fixed_start < end else end - _dt.timedelta(days=1)
    return start, end


def _ticks(start: _dt.date, end: _dt.date) -> list[dict]:
    ticks: list[dict] = []
    for yr in range(start.year, end.year + 1):
        jan = _dt.date(yr, 1, 1)
        if jan < start:
            jan = start
        ticks.append({"label": str(yr), "pct": _pct(jan, start, end)})
    if end.year - start.year + 1 > 11:
        ticks = [t for i, t in enumerate(ticks) if i % 2 == 0 or i == len(ticks) - 1]
    # drop labels that would sit too close together (short first/last years)
    spaced: list[dict] = []
    for t in ticks:
        if not spaced or t["pct"] - spaced[-1]["pct"] >= 6.0:
            spaced.append(t)
        elif t is ticks[-1] and t["pct"] - spaced[-1]["pct"] >= 3.0:
            spaced.append(t)
    return spaced


def _first(events: list[dict], group: str, code: str) -> str:
    for ev in events:
        if ev.get("group") == group and ev.get("code") == code:
            return ev.get("actual") or ev.get("announcement") or ""
    return ""


def _timeline_dots(events: list[dict], start: _dt.date, end: _dt.date) -> dict[str, dict]:
    buckets: dict[str, list[dict]] = {g: [] for g in GROUPS}
    pre: dict[str, int] = {g: 0 for g in GROUPS}
    for ev in events:
        day = _date(ev.get("announcement") or ev.get("actual"))
        group = ev.get("group") or ""
        if not day or group not in buckets:
            continue
        if day < start:
            pre[group] += 1
            continue
        eff = str(ev.get("announcement") or ev.get("actual") or "")
        code = ev.get("code") or ""
        buckets[group].append({
            "id": ev.get("id") or "", "code": code,
            "left": _pct(day, start, end), "date": eff,
            "title": f"{ev.get('id') or ''} · {code} · {eff}",
        })
    out = {}
    for g in GROUPS:
        dots = sorted(buckets[g], key=lambda d: (d["left"], d["id"]))
        out[g] = {"count": len(dots), "preCount": pre[g], "dots": dots}
    return out


def _annotations(events: list[dict], start: _dt.date, end: _dt.date) -> dict[str, list[dict]]:
    """Visible data-point annotations on the timeline chart (direct labels for notable points).

    Per lane: pick notable codes by priority, keep at most one label per date, cap the lane, then assign a
    collision-free vertical level (0..n) from estimated label width so labels never overlap each other.
    """
    def mk(ev: dict) -> dict | None:
        day = _date(ev.get("announcement") or ev.get("actual"))
        if not day or day < start:
            return None
        eff = str(ev.get("announcement") or ev.get("actual") or "")
        code = ev.get("code") or ""
        return {
            "id": ev.get("id") or "", "code": code,
            "left": _pct(day, start, end), "date": eff,
            "text": f"{code} · {eff}",
            "title": f"{ev.get('id')} · {code} · {ev.get('label') or ''}",
            "level": 0,
        }

    def layout(items: list[dict]) -> list[dict]:
        items = sorted(items, key=lambda m: (m["left"], m["id"]))
        levels: list[list[tuple[float, float]]] = []
        for m in items:
            width = max(5.0, len(m["text"]) * 0.62)  # estimated width as % of the plot axis
            lo, hi = m["left"] - width / 2.0, m["left"] + width / 2.0
            lvl = None
            for i, spans in enumerate(levels):
                if all(hi + 1.0 < a or lo - 1.0 > b for a, b in spans):
                    lvl = i
                    break
            if lvl is None:
                lvl = len(levels)
                levels.append([])
            levels[lvl].append((lo, hi))
            m["level"] = min(lvl, 2)
        return items

    out: dict[str, list[dict]] = {g: [] for g in GROUPS}

    # D — all notable M&A events, deduped by date, up to 4
    d_prio = {"MA_ANN": 0, "MA_VOTE": 1, "MA_CLOSE": 2, "DELIST": 3, "FORM25": 3, "MA_SUSPEND": 4}
    d_events = [e for e in events if e.get("group") == "D"]
    d_events.sort(key=lambda e: (d_prio.get(e.get("code") or "", 9),
                                 e.get("actual") or e.get("announcement") or "9999", e.get("id") or ""))
    picked: list[dict] = []
    seen_dates: set[str] = set()
    for ev in d_events:
        m = mk(ev)
        if not m or m["date"] in seen_dates:
            continue
        seen_dates.add(m["date"])
        picked.append(m)
        if len(picked) >= 4:
            break
    out["D"] = layout(picked)

    # A — approval / CRL / substantive milestones, deduped by date, up to 4
    prio = {"APPROVAL": 0, "CRL": 0, "ADCOM": 1, "HOLD": 1, "SUB": 2, "RECEIPT": 2,
            "ACCEPT": 2, "RESULT3": 3, "END3": 3, "FPI3": 3, "DISC": 4}
    a_events = [e for e in events if e.get("group") == "A"]
    a_events.sort(key=lambda e: (prio.get(e.get("code") or "", 9),
                                 e.get("actual") or e.get("announcement") or "9999",
                                 e.get("id") or ""))
    picked = []
    picked_codes: set[str] = set()
    seen_dates = set()
    for ev in a_events:
        if len(picked) >= 4:
            break
        code = ev.get("code") or ""
        if code in picked_codes:
            continue
        m = mk(ev)
        if not m or m["date"] in seen_dates:
            continue
        picked_codes.add(code)
        seen_dates.add(m["date"])
        picked.append(m)
    out["A"] = layout(picked)

    for g in ("B", "C"):
        evs = [e for e in events if e.get("group") == g]
        evs.sort(key=lambda e: (e.get("actual") or e.get("announcement") or "9999", e.get("id") or ""))
        items, seen = [], set()
        for ev in evs:
            m = mk(ev)
            if not m or m["date"] in seen:
                continue
            seen.add(m["date"])
            items.append(m)
            if len(items) >= 2:
                break
        out[g] = layout(items)
    return out


def _trial_gantt(trials: list[dict], events: list[dict], start: _dt.date, end: _dt.date,
                 as_of: str) -> list[dict]:
    markers: dict[str, list[dict]] = {}
    for ev in events:
        if (ev.get("evidence") or {}).get("source_kind") != "ct_silver_v2":
            continue
        src = ev.get("source") or ""
        if "/study/" not in src:
            continue
        nct = src.rsplit("/study/", 1)[-1].strip()
        day = _date(ev.get("actual") or ev.get("announcement"))
        if not day or day < start:
            continue
        code = ev.get("code") or ""
        if code == "DISC":
            cls = "mk-d"
        elif code.startswith("FPI"):
            cls = "mk-f"
        elif code.startswith("END"):
            cls = "mk-e"
        elif code.startswith("RESULT"):
            cls = "mk-r"
        elif code == "HOLD":
            cls = "mk-h"
        else:
            cls = "mk-e"
        markers.setdefault(nct, []).append({
            "code": code, "left": _pct(day, start, end),
            "title": f"{code} · {ev.get('actual') or ev.get('announcement')} · {ev.get('label') or ''}",
            "cls": cls,
        })
    rows = []
    active_status = ("recruiting", "active_not_recruiting", "enrolling_by_invitation",
                     "not_yet_recruiting", "suspended")
    for tr in sorted(trials, key=lambda t: (t.get("start_date") or t.get("first_posted") or "9999",
                                             t.get("nct_id") or "")):
        nct = tr.get("nct_id") or ""
        raw_d0 = _date(tr.get("start_date") or tr.get("first_posted"))
        raw_d1 = _date(tr.get("completion_date") or tr.get("primary_completion_date"))
        if raw_d1 is None and raw_d0 is not None and (tr.get("status") or "") in active_status:
            raw_d1 = _date(as_of)
        pre_axis = bool(raw_d1 and raw_d1 < start)
        clipped_start = bool(raw_d0 and raw_d0 < start)
        if pre_axis:
            left, width = 0.0, 0.0
        else:
            d0 = max(raw_d0, start) if clipped_start and raw_d0 else raw_d0
            left = _pct(d0, start, end) if d0 else None
            right = _pct(raw_d1, start, end) if raw_d1 else None
            if left is not None and right is not None and right < left:
                right = left
            width = round(max(0.6, (right - left)), 2) if (left is not None and right is not None) else 0.0
        phase = tr.get("phase") or ""
        rows.append({
            "nct": nct, "name": tr.get("acronym") or nct,
            "phase": PHASE_SHORT.get(phase, phase.replace("_", " ").title()) if phase else "phase n/a",
            "phaseClass": PHASE_CLASS.get(phase, "phn"),
            "left": left, "width": width,
            "preAxis": pre_axis, "clippedStart": clipped_start,
            "dates": f"{tr.get('start_date') or tr.get('first_posted') or '—'} → "
                     f"{tr.get('completion_date') or tr.get('primary_completion_date') or '—'}",
            "markers": sorted(markers.get(nct, []), key=lambda m: m["left"]),
        })
    return rows


def _program_progress(programs: list[dict], events: list[dict], start: _dt.date,
                      end: _dt.date) -> list[dict]:
    rows = []
    for prog in programs:
        pid = prog.get("id") or ""
        evs = [e for e in events if e.get("group") == "A" and e.get("project") == pid]
        evs.sort(key=lambda e: (e.get("actual") or e.get("announcement") or "9999", e.get("id") or ""))
        idx = 0
        marks: list[dict] = []
        seen_slots: set[tuple] = set()
        for ev in evs:
            code = ev.get("code") or ""
            phase = ev.get("phase") or ""
            slot = None
            if code == "DISC":
                slot = 0
            elif code.startswith("FPI") and code[-1].isdigit():
                slot = min(3, int(code[-1]))
            elif code.startswith("END") and code[-1].isdigit():
                slot = min(3, int(code[-1]))
            elif code.startswith("RESULT") and code[-1].isdigit():
                slot = min(3, int(code[-1]))
            elif code == "HOLD":
                slot = PHASE_IDX.get(phase, 1)
            elif code in ("APPROVAL", "CRL", "SUB", "RECEIPT", "ACCEPT", "ADCOM"):
                slot = 4
            if phase in PHASE_IDX:
                idx = max(idx, PHASE_IDX[phase])
            if slot is not None:
                idx = max(idx, slot)
                key = (slot, code)
                if key not in seen_slots:
                    seen_slots.add(key)
                    marks.append({
                        "left": slot * 20 + 10,
                        "title": f"{code} · {ev.get('actual') or ev.get('announcement') or '—'} · "
                                 f"{ev.get('label') or ''}",
                    })
        dots = []
        for ev in evs:
            day = _date(ev.get("actual") or ev.get("announcement"))
            if day and day >= start:
                dots.append({
                    "left": _pct(day, start, end),
                    "title": f"{ev.get('code')} · {ev.get('actual') or ev.get('announcement')} · "
                             f"{ev.get('label') or ''}",
                })
        last = evs[-1] if evs else None
        last_text = (f"{last.get('code')} · {last.get('actual') or last.get('announcement') or ''}"
                     if last else "no CT milestone events")
        if not evs:
            idx = -1
        rows.append({
            "id": pid, "drug": prog.get("drug") or "", "indication": prog.get("indication") or "",
            "route": prog.get("route") or "", "application": prog.get("application") or "",
            "stageIdx": idx,
            "stageLabel": STAGE_LABELS[idx] if idx >= 0 else "No CT events (phase unknown)",
            "marks": marks, "dots": dots, "count": len(evs), "last": last_text,
        })
    return rows


def _matrix(matrix: list[dict]) -> dict:
    labels: list[str] = []
    if matrix and matrix[0].get("cross_sections"):
        labels = [c.get("label") or c.get("key") or "" for c in matrix[0]["cross_sections"]]
    rows = []
    for prog in matrix:
        cells = []
        for c in prog.get("cross_sections") or []:
            decisions = [
                {"application": d.get("application") or "", "outcome": d.get("outcome") or "",
                 "date": d.get("date") or ""}
                for d in (c.get("decisions") or [])
            ]
            cells.append({
                "label": c.get("label") or "", "date": c.get("date") or "",
                "state": c.get("state") or "", "flags": list(c.get("flags") or []),
                "decisions": decisions, "coverageGap": bool(c.get("coverage_gap")),
            })
        rows.append({
            "program": prog.get("program") or "", "drug": prog.get("drug") or "",
            "indication": prog.get("indication") or "", "route": prog.get("route") or "",
            "application": prog.get("application") or "", "cells": cells,
        })
    summary = []
    state_order = ["Phase 3", "Phase 2", "Phase 1", "Phase 4", "No trial", "coverage_gap"]
    for idx, label in enumerate(labels):
        states: Counter = Counter()
        flags: Counter = Counter()
        decisions = 0
        for r in rows:
            if idx >= len(r["cells"]):
                continue
            c = r["cells"][idx]
            states["coverage_gap" if c["coverageGap"] else (c["state"] or "—")] += 1
            for f in c["flags"]:
                flags[f] += 1
            decisions += len(c["decisions"])
        ordered = []
        for st in state_order + sorted(k for k in states if k not in state_order):
            if states.get(st) and st not in [o["state"] for o in ordered]:
                ordered.append({"state": st, "count": states[st]})
        dates = [r["cells"][idx]["date"] for r in rows
                 if idx < len(r["cells"]) and r["cells"][idx]["date"]]
        summary.append({
            "label": label, "date": min(dates) if dates else "", "total": len(rows), "states": ordered,
            "flags": [{"flag": f, "count": n}
                      for f, n in sorted(flags.items(), key=lambda kv: (-kv[1], kv[0]))],
            "decisions": decisions,
        })
    return {"crossSectionLabels": labels, "rows": rows, "summary": summary}


def _key_dates(report: dict, events: list[dict]) -> list[dict]:
    window = report.get("window") or {}
    approval = ""
    approvals = [e for e in events if e.get("group") == "A" and e.get("code") == "APPROVAL"
                 and (e.get("evidence") or {}).get("source_kind") == "fda_event"
                 and e.get("actual") and str(e.get("actual"))[:4].isdigit()]
    if approvals:
        approval = min(e.get("actual") for e in approvals)
    ma_ann = _first(events, "D", "MA_ANN")
    cards = [
        ("ipo", "IPO / Day 1", window.get("ipo") or "—", "first trade day"),
        ("approval", "First FDA approval", approval or "—", "fda_approval_event"),
        ("ma_ann", "Acquisition announced", ma_ann or "—", "8-K merger announcement"),
        ("close", "Merger close", window.get("close") or "—", window.get("delistBasis") or "completion"),
        ("delist", "Delisting", window.get("delist") or "—", "Form 25 / delisting basis"),
        ("as_of", "Observation cut-off", report.get("as_of") or "—", "as_of · data cut-off"),
    ]
    return [{"key": k, "label": l, "value": v, "sub": s} for k, l, v, s in cards]


def _method(report: dict, pending: list[dict]) -> dict:
    events = report.get("events") or []
    kinds = Counter((e.get("evidence") or {}).get("source_kind") or "n/a" for e in events)
    ptypes = Counter(p.get("type") for p in pending)
    notes = [
        ("Observation-date rule",
         "At an observation date only events with announcement ≤ date are shown; the actual-date view "
         "keeps the same disclosed set and orders it by actual. Blank-announcement events appear only in "
         "the actual-date view and in the pending-verification list."),
        ("Announcement date for CT milestones",
         "Version date of the first registry version in which the milestone appears; single-version trials "
         "fall back to first_posted when actual predates it, otherwise the announcement is left blank and "
         "a pending item is recorded."),
        ("Closed enum & validation gate",
         "Every event carries one of the five groups (A/Q/B/C/D) and a code from the closed lifecycle event enum; the "
         "gate validates required fields, enum membership, dates, source-or-pending and rejects CJK labels."),
        ("Price-free by contract",
         "The company lifecycle review is price-free (market_data_stage: none). No price series exists in "
         "the platform data; the price-overlay feasibility note lives in findings §9."),
        ("Coverage & gaps",
         "Every gap is named — see gap-owner.csv and validation-report.md in ../findings/. Pending items "
         "capture missing dates, source conflicts, undisclosed amounts and quarterly coverage scope."),
        ("Reproducibility",
         "as_of is the only date anchor in artifact content; extraction facts are pinned "
         "(extraction_pins.json) and replayed on re-runs; identical inputs produce byte-identical "
         "artifacts."),
    ]
    return {
        "notes": [{"title": t, "text": d} for t, d in notes],
        "evidenceSources": [{"kind": k, "count": v} for k, v in sorted(kinds.items())],
        "pendingTypes": [{"type": k, "count": v} for k, v in sorted(ptypes.items())],
        "links": LINKS,
        "priceFree": True,
        "eventCount": len(events),
        "pendingCount": len(pending),
    }


_CITE_RE = re.compile(r"\b((?:sec|ect|fda|ref)\d+)\b", re.IGNORECASE)
_PAGE_RE = re.compile(r":?page\s*(\d+)", re.IGNORECASE)
_CITE_ORDER = {"sec": 0, "ect": 1, "fda": 2, "ref": 3}


def _cite_key(citation_id: str, page: int = 0) -> tuple:
    m = re.match(r"([a-z]+)(\d+)", citation_id or "")
    if not m:
        return (9, citation_id or "", page)
    return (_CITE_ORDER.get(m.group(1), 9), int(m.group(2)), page)


_DOSE_LEAD_RE = re.compile(r"^\s*\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ug|g|ml|units?)\s+", re.IGNORECASE)
_DOSE_TAIL_RE = re.compile(r"\s+\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ug|g|ml|units?|%)\b.*$", re.IGNORECASE)


def _drug_keys(raw: str) -> list[str]:
    s = re.sub(r"\s+", " ", (raw or "").strip().lower())
    if not s:
        return []
    inside = [re.sub(r"\s+", " ", x).strip() for x in re.findall(r"\(([^)]+)\)", s)]
    base = re.sub(r"\([^)]*\)", " ", s)
    base = re.sub(r"\s+", " ", base).strip()
    candidates: list[str] = [s, base, *inside]
    for cand in list(candidates):
        cleaned = _DOSE_LEAD_RE.sub("", cand)
        cleaned = _DOSE_TAIL_RE.sub("", cleaned).strip()
        candidates.append(cleaned)
    keys: list[str] = []
    for k in candidates:
        if k and k not in keys:
            keys.append(k)
    return keys


def _drug_card_index(rows: list[dict] | None) -> tuple[dict[str, dict], dict[str, dict]]:
    primary: dict[str, dict] = {}
    synonym: dict[str, dict] = {}
    for row in sorted(rows or [], key=lambda r: str(r.get("chembl_id") or "")):
        if not row.get("chembl_id"):
            continue
        for k in _drug_keys(str(row.get("name") or "")):
            primary.setdefault(k, row)
        syns = row.get("synonyms") or []
        if isinstance(syns, str):
            try:
                syns = json.loads(syns)
            except ValueError:
                syns = []
        for syn in syns if isinstance(syns, list) else []:
            for k in _drug_keys(str(syn)):
                synonym.setdefault(k, row)
    return primary, synonym


def _drug_cards(programs: list[dict], rows: list[dict] | None) -> tuple[list[dict], dict[str, dict]]:
    """Match program drugs to pipeline.drug_knowledge → drug-knowledge card links (/v/CHEMBL…/med1/page1)."""
    if not rows:
        return [], {}
    primary, synonym = _drug_card_index(rows)
    cards: dict[str, dict] = {}
    program_cards: dict[str, dict] = {}
    for prog in programs:
        pid = prog.get("id") or ""
        drug = prog.get("drug") or ""
        row = None
        for key in _drug_keys(drug):
            row = primary.get(key) or synonym.get(key)
            if row:
                break
        if not row:
            continue
        cid = str(row.get("chembl_id"))
        card = cards.get(cid)
        if card is None:
            card = {
                "chembl_id": cid, "name": str(row.get("name") or ""),
                "url": f"https://agentii.ai/v/{cid}/med1/page1",
                "programs": [], "drug_labels": [],
            }
            cards[cid] = card
        if pid and pid not in card["programs"]:
            card["programs"].append(pid)
        if drug and drug not in card["drug_labels"]:
            card["drug_labels"].append(drug)
        program_cards[pid] = {"chembl_id": cid, "name": card["name"], "url": card["url"]}
    return list(cards.values()), program_cards


BASIS_LABELS = {
    "locator": "explicit locator page",
    "content": "content match in page text",
    "cover": "cover page (filing date)",
    "opening": "opening page (transcript)",
    "page1": "page 1",
}


def _link_basis(ev: dict, citation_id: str, page: int) -> str:
    evi = ev.get("evidence") or {}
    for blob in (evi.get("locator") or "", ev.get("note") or ""):
        m = _PAGE_RE.search(str(blob))
        if m and int(m.group(1)) == page:
            return "locator"
    code = (ev.get("code") or "").upper()
    note = str(ev.get("note") or "").lower()
    label = str(ev.get("label") or "").lower()
    if page > 1:
        return "content"
    if (citation_id or "").startswith("ect") or "transcript" in note or "transcript" in label:
        return "opening"
    if code == "FILING" or any(x in note for x in ("10-k", "10-q", "20-f")):
        return "cover"
    if code == "EARNINGS" or "8-k" in note:
        return "content"
    return "page1"


def _event_view_links(ticker: str, ev: dict, page_map: dict | None = None) -> list[dict]:
    """Extract spec 041 citation links from an event (secN / ectN / fdaN / refN tokens).

    `page_map` maps (event_id, citation_id) → resolved silver page (see citation_pages.py);
    when absent, the locator page is used, else page1.
    """
    evi = ev.get("evidence") or {}
    source_blob = (ev.get("source") or "").lower()
    source_tokens = set(_CITE_RE.findall(source_blob))
    tokens: list[str] = []
    for blob in (ev.get("source") or "", ev.get("note") or "", evi.get("locator") or ""):
        for tok in _CITE_RE.findall(blob.lower()):
            if tok not in tokens:
                tokens.append(tok)
    if not tokens:
        return []
    default_page = 1
    for blob in (evi.get("locator") or "", ev.get("note") or ""):
        m = _PAGE_RE.search(blob)
        if m:
            default_page = int(m.group(1))
            break
    eid = ev.get("id") or ""
    owner = (ticker or "").upper()
    # source-derived citation first (primary), then deterministic citation order
    tokens.sort(key=lambda t: (0 if t in source_tokens else 1, _cite_key(t, 0)))
    links = []
    for tok in tokens:
        page = default_page
        if page_map and (eid, tok) in page_map:
            page = int(page_map[(eid, tok)])
        basis = _link_basis(ev, tok, page)
        links.append({
            "citation_id": tok, "page": page,
            "url": f"https://agentii.ai/v/{owner}/{tok}/page{page}",
            "label": f"{owner} {tok} p.{page}",
            "basis": basis, "basis_label": BASIS_LABELS[basis],
        })
    return links


def _view_links(report: dict, events: list[dict], page_map: dict | None = None,
                programs: list[dict] | None = None, drug_knowledge: list[dict] | None = None) -> dict:
    """agentii.ai view-page references: document citations derived from events + shared universe links."""
    ticker = (report.get("ticker") or "").upper()
    event_views: dict[str, list[dict]] = {}
    docs: dict[tuple[str, int], dict] = {}
    for ev in events:
        links = _event_view_links(ticker, ev, page_map)
        if not links:
            continue
        eid = ev.get("id") or ""
        if eid:
            event_views[eid] = links
        for link in links:
            key = (link["citation_id"], link["page"])
            doc = docs.get(key)
            if doc is None:
                doc = {
                    "citation_id": link["citation_id"], "page": link["page"],
                    "url": link["url"], "label": link["label"], "events": [],
                }
                docs[key] = doc
            if eid and eid not in doc["events"]:
                doc["events"].append(eid)
    doc_list = sorted(docs.values(), key=lambda d: _cite_key(d["citation_id"], d["page"]))
    for doc in doc_list:
        doc["events"].sort()
    base = [
        {
            "key": "drugs_universe", "label": "Drug universe snapshot",
            "url": "https://agentii.ai/v/universe/drugs1/page1",
            "desc": "universe/drugs1/page1 · FDA drug universe (29,277 application rows; 100 rows/page)",
        },
        {
            "key": "devices_universe", "label": "Device universe snapshot",
            "url": "https://agentii.ai/v/universe/devices1/page1",
            "desc": "universe/devices1/page1 · FDA device universe (231,315 submission rows; 100 rows/page)",
        },
    ]
    basis_counts: Counter = Counter()
    for links in event_views.values():
        for link in links:
            basis_counts[link["basis"]] += 1
    page_stats = [
        {"key": key, "label": BASIS_LABELS[key], "count": basis_counts[key]}
        for key in ("content", "locator", "cover", "opening", "page1") if basis_counts.get(key)
    ]
    drug_cards, program_cards = _drug_cards(programs or [], drug_knowledge)
    return {
        "base": base,
        "documents": doc_list,
        "eventViews": event_views,
        "documentCount": len(doc_list),
        "linkedEventCount": len(event_views),
        "pageStats": page_stats,
        "drugCards": drug_cards,
        "programCards": program_cards,
        "drugCardsCount": len(drug_cards),
    }


DISCLOSURE_BUCKETS = [
    ("ahead", "Announced ahead (< 0 d)", "version/disclosure date precedes the event date"),
    ("same", "Same day (0 d)", "announcement date equals actual date"),
    ("late1", "Late 1–30 d", "disclosed within 30 days after the event date"),
    ("late2", "Late 31–90 d", "disclosed 31–90 days after the event date"),
    ("late3", "Late > 90 d", "disclosed more than 90 days after the event date"),
]


def _disclosure_timing(events: list[dict]) -> dict:
    """Disclosure-date vs actual-date timing: buckets + largest late examples (price-free)."""
    buckets = {k: 0 for k, _, _ in DISCLOSURE_BUCKETS}
    pairs: list[tuple[int, dict]] = []
    for ev in events:
        actual = _date(ev.get("actual"))
        ann = _date(ev.get("announcement"))
        if not actual or not ann:
            continue
        lag = (ann - actual).days
        pairs.append((lag, ev))
        if lag < 0:
            buckets["ahead"] += 1
        elif lag == 0:
            buckets["same"] += 1
        elif lag <= 30:
            buckets["late1"] += 1
        elif lag <= 90:
            buckets["late2"] += 1
        else:
            buckets["late3"] += 1
    total = len(pairs)
    rows = []
    for key, label, desc in DISCLOSURE_BUCKETS:
        count = buckets[key]
        rows.append({
            "key": key, "label": label, "count": count, "late": key.startswith("late"),
            "pct": round(count / total * 100.0, 1) if total else 0.0, "desc": desc,
        })
    late = [(lag, ev) for lag, ev in pairs if lag > 0]
    late.sort(key=lambda kv: (-kv[0], kv[1].get("id") or ""))
    examples = [
        {"id": ev.get("id") or "", "code": ev.get("code") or "",
         "actual": ev.get("actual") or "", "announcement": ev.get("announcement") or "",
         "lag": lag, "label": ev.get("label") or ""}
        for lag, ev in late[:5]
    ]
    return {"total": total, "buckets": rows, "examples": examples}


def _highlights(report: dict, events: list[dict], programs: list[dict], trials: list[dict],
                pending: list[dict], prog_rows: list[dict], start: _dt.date, as_of: str) -> list[str]:
    """Factual, data-derived review highlights (no price; no invented conclusions)."""
    counts = Counter(e.get("group") for e in events)
    kinds = Counter((e.get("evidence") or {}).get("source_kind") or "n/a" for e in events)
    items: list[str] = []
    items.append(f"{len(events)} lifecycle events across five groups — "
                 + ", ".join(f"{g} {counts.get(g, 0)}" for g in GROUPS) + ".")
    if trials or programs:
        if prog_rows:
            best_idx = max(r["stageIdx"] for r in prog_rows)
            best_label = STAGE_LABELS[best_idx] if best_idx >= 0 else "phase unknown"
            n_best = sum(1 for r in prog_rows if r["stageIdx"] == best_idx)
            items.append(f"{len(trials)} clinical trials · {len(programs)} programs · furthest stage: "
                         f"{best_label} ({n_best} program{'s' if n_best != 1 else ''}).")
        else:
            items.append(f"{len(trials)} clinical trials · {len(programs)} programs.")
    approvals = [e for e in events if e.get("group") == "A" and e.get("code") == "APPROVAL"
                 and (e.get("evidence") or {}).get("source_kind") == "fda_event" and e.get("actual")]
    if approvals:
        dates = sorted(str(e["actual"])[:10] for e in approvals)
        items.append(f"{len(approvals)} FDA approval event{'s' if len(approvals) != 1 else ''} in "
                     f"platform data (first {dates[0]}).")
    else:
        items.append("No FDA approval event in the platform data.")
    window = report.get("window") or {}
    ma_ann = _first(events, "D", "MA_ANN")
    close = window.get("close") or ""
    delist = window.get("delist") or ""
    if ma_ann or close or delist:
        bits = []
        if ma_ann:
            bits.append(f"announced {ma_ann}")
        if close:
            bits.append(f"closed {close}")
        bits.append(f"delisting {delist}" if delist else "delisting not stated in platform data")
        items.append("Acquisition path — " + " · ".join(bits) + ".")
    else:
        items.append(f"Active company — lifecycle window ends at as_of {as_of} "
                     f"(no acquisition or delisting boundary).")
    if pending:
        ptypes = Counter(p.get("type") for p in pending)
        items.append(f"Pending verification: {len(pending)} items ("
                     + ", ".join(f"{k} {v}" for k, v in sorted(ptypes.items())) + ").")
    pre_axis = 0
    for ev in events:
        day = _date(ev.get("announcement") or ev.get("actual"))
        if day and day < start:
            pre_axis += 1
    items.append(f"Chart axis {AXIS_START} → {as_of} (SEC filing text starts 2022-01-01); "
                 f"{pre_axis} earlier events stay in the events table.")
    items.append("Evidence sources: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) + ".")
    return items


def build(report: dict, pending: list[dict], page_map: dict | None = None,
          drug_knowledge: list[dict] | None = None) -> dict:
    """Build the shared view model for one company. Deterministic for the same report + pending.

    `page_map` (optional) carries resolved silver pages from citation_pages.py.
    """
    events = report.get("events") or []
    programs = report.get("programs") or []
    trials = report.get("trials") or []
    matrix = report.get("pipeline_matrix") or []
    window = report.get("window") or {}
    as_of = report.get("as_of") or ""
    start, end = _axis_bounds(window, events, trials, as_of)
    ticks = _ticks(start, end)
    counts = Counter(e.get("group") for e in events)
    kinds = Counter((e.get("evidence") or {}).get("source_kind") or "n/a" for e in events)
    by_codes = {g: Counter(e.get("code") for e in events if e.get("group") == g) for g in GROUPS}

    groups = [
        {
            "key": g, "label": GROUP_META[g]["label"], "short": GROUP_META[g]["short"],
            "color": GROUP_META[g]["color"], "desc": GROUP_META[g]["desc"],
            "count": counts.get(g, 0),
            "codes": [{"code": c, "count": n} for c, n in
                      sorted(by_codes[g].items(), key=lambda kv: (-kv[1], kv[0]))[:6]],
        }
        for g in GROUPS
    ]
    kpis = [
        {"key": "events", "label": "Events", "value": len(events), "sub": "all groups"},
        {"key": "ct", "label": "CT milestones", "value": kinds.get("ct_silver_v2", 0),
         "sub": "ct_silver_v2 evidence"},
        {"key": "fda", "label": "FDA events", "value": kinds.get("fda_event", 0),
         "sub": "approval / target / decisions"},
        {"key": "q", "label": "Filing-based Q", "value": counts.get("Q", 0),
         "sub": "FILING + EARNINGS"},
        {"key": "text", "label": "Text-extracted", "value": kinds.get("text_extraction", 0),
         "sub": "pinned quotes"},
        {"key": "trials", "label": "Trials", "value": len(trials), "sub": "CT inventory"},
        {"key": "programs", "label": "Programs", "value": len(programs), "sub": "drug × indication"},
        {"key": "pending", "label": "Pending", "value": len(pending), "sub": "verification items"},
    ]

    ms = report.get("measures") or {}
    lrd = ms.get("listing_rel_day") or {}
    lag = ms.get("disclosure_lag") or {}
    sd = ms.get("stage_duration") or []
    ma = ms.get("ma_duration")
    ev_index = {e.get("id"): e for e in events}
    samples = [
        {"id": k, "days": v, "title": (ev_index.get(k) or {}).get("label") or ""}
        for k, v in sorted(lrd.items(), key=lambda kv: (kv[1], kv[0]))[:8]
    ]
    measures = {
        "cards": [
            {"key": "lrd", "value": str(len(lrd)), "label": "Listing-relative days",
             "sub": "events mapped to Day 1 (= IPO)"},
            {"key": "lag", "value": str(len(lag)), "label": "Disclosure lag entries",
             "sub": "announcement − actual (days)"},
            {"key": "stage", "value": str(len(sd)), "label": "Stage durations",
             "sub": "consecutive confirmed A-group dates"},
            {"key": "ma", "value": str(ma) if ma is not None else "—", "label": "M&A duration",
             "sub": "close − first formal announcement (days)"},
        ],
        "samples": samples,
    }

    window_out = {k: window.get(k) or "" for k in ("ipo", "lastTrade", "close", "delist", "delistBasis")}
    company = {
        "name": report.get("company") or "",
        "ticker": report.get("ticker") or "",
        "title": f"{report.get('company') or report.get('ticker') or ''} — Four-Category Event Review",
        "cik": report.get("cik") or "",
        "exchange": report.get("exchange") or "",
        "listingType": report.get("listingType") or "",
        "as_of": as_of,
        "window": window_out,
        "windowLabel": f"{window_out['ipo'] or '—'} → "
                       f"{window_out['delist'] or window_out['close'] or as_of}",
    }
    timeline = _timeline_dots(events, start, end)
    annotations = _annotations(events, start, end)
    for g in GROUPS:
        timeline[g]["annotations"] = annotations[g]
    prog_rows = _program_progress(programs, events, start, end)
    stage_counts = Counter(r["stageIdx"] for r in prog_rows)
    prog_summary = [
        {"idx": idx, "label": STAGE_LABELS[idx], "count": stage_counts[idx]}
        for idx in range(len(STAGE_LABELS)) if stage_counts.get(idx)
    ]
    if stage_counts.get(-1):
        prog_summary.append({"idx": -1, "label": "No CT events (phase unknown)",
                             "count": stage_counts[-1]})
    return {
        "schema": SCHEMA,
        "company": company,
        "axis": {"start": start.isoformat(), "end": end.isoformat(), "ticks": ticks,
                 "note": f"{AXIS_START} → {as_of} (SEC filing text starts 2022-01-01)"},
        "groups": groups,
        "keyDates": _key_dates(report, events),
        "kpis": kpis,
        "highlights": _highlights(report, events, programs, trials, pending, prog_rows, start, as_of),
        "timeline": timeline,
        "density": {"years": [str(y) for y in range(start.year, end.year + 1)]},
        "disclosureTiming": _disclosure_timing(events),
        "trialGantt": {"legend": LEGEND_GANTT, "rows": _trial_gantt(trials, events, start, end, as_of)},
        "programProgress": {
            "stageLabels": STAGE_LABELS, "legend": LEGEND_PROGRESS,
            "rows": prog_rows, "summary": prog_summary,
        },
        "matrix": _matrix(matrix),
        "measures": measures,
        "viewLinks": _view_links(report, events, page_map, programs, drug_knowledge),
        "method": _method(report, pending),
        "pendingSummary": {
            "total": len(pending),
            "byType": [{"type": k, "count": v}
                       for k, v in sorted(Counter(p.get("type") for p in pending).items())],
        },
    }
