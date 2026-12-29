"""Q group from `pipeline.src_documents` + B/C/D/A3 candidate selection (FR-029–FR-032, FR-023).

Q events: 10-Q/10-K → FILING; earnings_call_transcript / 8-K `earnings_release` /
8-K `results_operations_2_02` → EARNINGS, one event per disclosure date (same filing_date from several docs =
one row, sources noted). `stage` = fiscal quarter `YYYY Qn` (rewritten from `YYYYQn`).

Quarterly coverage: enumerate the company's quarters from its earliest Q disclosure quarter to the `as_of`
quarter; a quarter with no filing or transcript is an uncovered period → pending verification.
"""

from __future__ import annotations

import re
from typing import Any

from . import config

EARNINGS_LABELS = {"earnings_release", "results_operations_2_02"}


def normalize_fiscal_quarter(value: str | None) -> str:
    s = (value or "").strip()
    m = re.match(r"^(\d{4})Q([1-4])$", s)
    if m:
        return f"{m.group(1)} Q{m.group(2)}"
    m = re.match(r"^(\d{4})\s*Q([1-4])$", s)
    if m:
        return f"{m.group(1)} Q{m.group(2)}"
    return ""


def quarter_of_date(date_str: str | None) -> str:
    if not date_str or len(date_str) < 7:
        return ""
    try:
        year = int(date_str[:4])
        month = int(date_str[5:7])
    except ValueError:
        return ""
    q = (month - 1) // 3 + 1
    return f"{year} Q{q}"


def quarter_range(start_q: str, end_q: str) -> list[str]:
    sy, sq = int(start_q[:4]), int(start_q[-1])
    ey, eq = int(end_q[:4]), int(end_q[-1])
    out = []
    y, q = sy, sq
    while (y, q) <= (ey, eq):
        out.append(f"{y} Q{q}")
        q += 1
        if q == 5:
            q = 1
            y += 1
    return out


def _labels(doc: dict) -> set[str]:
    labels = doc.get("secondary_labels") or []
    if isinstance(labels, str):
        labels = [labels]
    return {str(x) for x in labels}


def _is_filing(doc: dict) -> bool:
    return (doc.get("form_type") or "") in ("10-Q", "10-K")


def _is_earnings(doc: dict) -> bool:
    ft = doc.get("form_type") or ""
    if ft == "earnings_call_transcript":
        return True
    return ft == "8-K" and bool(_labels(doc) & EARNINGS_LABELS)


def _doc_quarter(doc: dict) -> str:
    q = normalize_fiscal_quarter(doc.get("fiscal_quarter"))
    if q:
        return q
    return quarter_of_date(doc.get("filing_date"))


def build_q_events(ticker: str, docs: list[dict], as_of: str) -> dict[str, Any]:
    """Derive Q-group events + quarterly coverage pending items for one ticker."""
    docs = [d for d in docs if d.get("ticker") == ticker]
    events: list[dict] = []
    pending: list[dict] = []

    # FILING: one per (form_type, filing_date), citations merged
    filings: dict[tuple[str, str], list[dict]] = {}
    for doc in docs:
        if _is_filing(doc) and doc.get("filing_date"):
            filings.setdefault((doc.get("form_type"), doc["filing_date"]), []).append(doc)
    for (form_type, filing_date), group in sorted(filings.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        group.sort(key=lambda d: (d.get("citation_id") or "", d.get("id") or ""))
        first = group[0]
        stage = _doc_quarter(first)
        citations = [d.get("citation_id") for d in group if d.get("citation_id")]
        events.append({
            "group": "Q",
            "project": "",
            "stage": stage,
            "code": "FILING",
            "label": f"{form_type} filing — {stage}" if stage else f"{form_type} filing",
            "phase": "",
            "actual": "",
            "actualText": "",
            "announcement": filing_date,
            "timeET": "",
            "target": "",
            "round": 0,
            "deal": "",
            "netM": None,
            "cashM": None,
            "note": "; ".join([form_type, *[c for c in citations if c]]),
            "source": f"src_documents/{citations[0]}" if citations else "",
            "evidence": {
                "source_kind": "src_documents",
                "field": "filing_date",
                "value": filing_date,
                "locator": ", ".join(citations) if citations else form_type,
            },
            "_ticker": ticker,
            "_section": "Q",
        })
        if not citations:
            pending.append({"type": "verification_scope", "ticker": ticker,
                            "field": "source", "detail": f"{form_type} {filing_date} has no citation_id"})

    # EARNINGS: one per filing_date
    earnings: dict[str, list[dict]] = {}
    for doc in docs:
        if _is_earnings(doc) and doc.get("filing_date"):
            earnings.setdefault(doc["filing_date"], []).append(doc)
    for filing_date, group in sorted(earnings.items()):
        group.sort(key=lambda d: (d.get("citation_id") or "", d.get("id") or ""))
        first = group[0]
        stage = _doc_quarter(first)
        citations = [d.get("citation_id") for d in group if d.get("citation_id")]
        forms = sorted({d.get("form_type") or "" for d in group})
        events.append({
            "group": "Q",
            "project": "",
            "stage": stage,
            "code": "EARNINGS",
            "label": f"Earnings disclosure — {stage}" if stage else "Earnings disclosure",
            "phase": "",
            "actual": "",
            "actualText": "",
            "announcement": filing_date,
            "timeET": "",
            "target": "",
            "round": 0,
            "deal": "",
            "netM": None,
            "cashM": None,
            "note": "; ".join(["/".join(forms), *[c for c in citations if c]]),
            "source": f"src_documents/{citations[0]}" if citations else "",
            "evidence": {
                "source_kind": "src_documents",
                "field": "filing_date",
                "value": filing_date,
                "locator": ", ".join(citations) if citations else "",
            },
            "_ticker": ticker,
            "_section": "Q",
        })
        if not citations:
            pending.append({"type": "verification_scope", "ticker": ticker,
                            "field": "source", "detail": f"EARNINGS {filing_date} has no citation_id"})

    # quarterly coverage
    q_docs = [d for d in docs if _is_filing(d) or _is_earnings(d)]
    covered: set[str] = set()
    for doc in q_docs:
        q = _doc_quarter(doc)
        if q:
            covered.add(q)
    start_q = min(covered) if covered else ""
    end_q = quarter_of_date(as_of)
    quarters: list[str] = quarter_range(start_q, end_q) if start_q and end_q and start_q <= end_q else []
    uncovered = [q for q in quarters if q not in covered]
    for q in uncovered:
        pending.append({
            "type": "verification_scope", "ticker": ticker, "field": "quarterly_coverage",
            "detail": f"{q} has no filing (10-Q/10-K) or transcript in src_documents",
        })

    return {
        "events": events,
        "pending": pending,
        "coverage": {"quarters": quarters, "covered": sorted(covered), "uncovered": uncovered},
    }


def candidate_docs(ticker: str, docs: list[dict]) -> dict[str, list[str]]:
    """Select candidate document ids per extraction group for one ticker (B/C/D/A3)."""
    docs = [d for d in docs if d.get("ticker") == ticker]
    b: list[str] = []
    c: list[str] = []
    d_ids: list[str] = []
    a3: list[str] = []

    asset_dates = sorted(
        d["filing_date"] for d in docs
        if "asset_transaction_2_01" in _labels(d) and d.get("filing_date")
    )
    first_asset = asset_dates[0] if asset_dates else None

    for doc in sorted(docs, key=lambda x: (x.get("filing_date") or "", x.get("citation_id") or "")):
        labels = _labels(doc)
        doc_id = doc.get("id") or ""
        if not doc_id:
            continue
        if labels & config.B_LABELS:
            b.append(doc_id)
        if labels & config.C_LABELS:
            c.append(doc_id)
        if labels & config.D_LABELS:
            d_ids.append(doc_id)
        elif first_asset and (doc.get("form_type") == "8-K") and (doc.get("filing_date") or "") > first_asset:
            d_ids.append(doc_id)
        if (doc.get("form_type") or "") in ("8-K", "earnings_call_transcript", "10-Q", "10-K"):
            a3.append(doc_id)

    # de-dup preserving order
    def uniq(seq):
        seen = set()
        out = []
        for x in seq:
            if x not in seen:
                seen.add(x)
                out.append(x)
        return out

    return {"B": uniq(b), "C": uniq(c), "D": uniq(d_ids), "A3": uniq(a3)}
