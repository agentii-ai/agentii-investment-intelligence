"""Pinned text extraction (FR-006 / FR-055 / D11).

Rule-based (deterministic, offline) reading of the existing filing page text (`src_silver_pages.page_content`)
and transcript turns (`transcript_turns.span_text`); every fact carries a verbatim quote + locator, verified
against the source text, and is pinned to `artifacts/_run/extraction_pins.json` keyed by
`(doc_id, quote_sha, prompt_version)`. Re-runs replay the pins and make no extraction call.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from . import config

MONEY_RE = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)\s*(million|billion)?", re.I)
NET_PROCEEDS_RE = re.compile(
    r"net proceeds of (?:approximately )?\$\s?([\d,]+(?:\.\d+)?)\s*(million|billion)?", re.I)
CASH_RE = re.compile(
    r"(?:upfront payment|milestone payment|payment|received)\s+(?:of\s+)?\$\s?([\d,]+(?:\.\d+)?)\s*(million|billion)?",
    re.I)


class Rule:
    __slots__ = ("group", "code", "pattern", "label", "scope")

    def __init__(self, group: str, code: str, pattern: str, label: str, scope: str = "any"):
        self.group = group
        self.code = code
        self.pattern = re.compile(pattern, re.I)
        self.label = label
        self.scope = scope  # any | first_asset | post_asset


RULES: list[Rule] = [
    # B — refinancing
    Rule("B", "ANN", r"announce[sd]? .{0,80}(?:public offering|offering of|private placement|registered direct offering)|commenced an underwritten public offering|launch of an underwritten public offering", "Public offering / financing announced"),
    Rule("B", "PRICE", r"pricing of (?:the|its) (?:public )?offering|public offering price of \$|purchase price of \$[\d.,]+ per share|announced the pricing", "Offering pricing"),
    Rule("B", "CLOSE", r"closing of the (?:public )?offering|completed the (?:sale|closing) of|announced the closing of the (?:offering|private placement)|net proceeds of", "Offering closing"),
    Rule("B", "SHOE", r"over-?allotment option|option to purchase .{0,40} additional shares", "Over-allotment option"),
    Rule("B", "ATM", r"at[- ]the[- ]market (?:offering|program|sales agreement|issuance)|ATM (?:offering|program)|\bsales agreement\b.{0,60}at[- ]the[- ]market", "At-the-market program"),
    # C — BD
    Rule("C", "LICENSE", r"exclusive license agreement|license agreement|licensing agreement", "License agreement"),
    Rule("C", "CO_DEV", r"collaboration (?:and license )?agreement|co-?development agreement|research collaboration|clinical trial agreement", "Collaboration / co-development agreement"),
    Rule("C", "EARN", r"milestone payment|milestone .{0,40}payment", "Milestone payment"),
    Rule("C", "CASH", r"upfront payment|received .{0,40}payment|payment of \$", "Cash received (upfront/milestone)"),
    # D — M&A
    Rule("D", "MA_ANN", r"Agreement and Plan of Merger|definitive merger agreement", "Merger agreement announced", scope="first_asset"),
    Rule("D", "MA_VOTE", r"held a special meeting of (?:shareholders|stockholders)|voted to approve|stockholders? (?:have )?approved the Merger|shareholders? (?:have )?approved the Merger", "Shareholder vote — merger approved", scope="post_asset"),
    Rule("D", "MA_CLOSE", r"Merger became effective|Merger was completed|completed the [Mm]erger|Merger had been consummated", "Merger completed", scope="post_asset"),
    Rule("D", "MA_CANCEL", r"terminated the [Mm]erger Agreement|termination of the [Mm]erger Agreement", "Merger agreement terminated", scope="post_asset"),
    Rule("D", "LAST", r"last day of trading|last trading day", "Last trading day", scope="post_asset"),
    Rule("D", "SUSPEND", r"suspension of trading|suspend trading|trading was halted|trading halted", "Trading suspended", scope="post_asset"),
    Rule("D", "FORM25", r"Form 25", "Form 25 filed", scope="post_asset"),
    Rule("D", "DELIST", r"delisting (?:will become|became|is) effective|removed from (?:Nasdaq )?listing", "Delisting effective", scope="post_asset"),
    # A3 — submission / decision / disclosure nodes
    Rule("A", "IND", r"submitted .{0,40}Investigational New Drug|submitted an? IND\b|filed an? IND\b", "IND submitted"),
    Rule("A", "IND_OK", r"IND .{0,40}(?:cleared|clearance|accepted|allowed)|Investigational New Drug .{0,40}(?:cleared|clearance|accepted|allowed)", "IND cleared"),
    Rule("A", "SUB", r"submitted .{0,60}(?:New Drug Application|NDA\b|BLA\b|Biologics License Application)|filed .{0,60}(?:New Drug Application|NDA\b|BLA\b)", "Regulatory submission"),
    Rule("A", "RECEIPT", r"filing acknowledgment|acknowledged receipt|FDA acknowledged", "FDA receipt acknowledged"),
    Rule("A", "ACCEPT", r"accepted (?:the .{0,30})?for (?:filing|review)|filing (?:was )?accepted", "FDA accepted filing"),
    Rule("A", "ADCOM", r"Advisory Committee", "Advisory committee"),
    Rule("A", "APPROVAL", r"FDA (?:has )?approved", "FDA approval"),
    Rule("A", "CRL", r"Complete Response Letter", "Complete Response Letter"),
]

RULES_BY_GROUP: dict[str, list[Rule]] = {}
for _r in RULES:
    RULES_BY_GROUP.setdefault(_r.group, []).append(_r)


def _page_num(page_no: str | None) -> int:
    m = re.search(r"(\d+)", page_no or "")
    return int(m.group(1)) if m else 10_000


def _quote_of(text: str, start: int, end: int, width: int = 120) -> str:
    """Quote the sentence containing the match (fallback: a window around the match when huge)."""
    sent_start = max(text.rfind(". ", 0, start), text.rfind("! ", 0, start),
                     text.rfind("? ", 0, start), text.rfind("\n", 0, start))
    sent_start = 0 if sent_start < 0 else sent_start + 2
    ends = [p for p in (text.find(". ", end), text.find("! ", end), text.find("? ", end),
                        text.find("\n", end)) if p != -1]
    sent_end = min(ends) + 1 if ends else len(text)
    quote = text[sent_start:sent_end].strip()
    if not quote or len(quote) > 400:
        lo = max(0, start - width)
        hi = min(len(text), end + width)
        quote = text[lo:hi].strip()
    return quote


def _money_millions(match: re.Match | None) -> float | None:
    if not match:
        return None
    num = match.group(1).replace(",", "")
    unit = (match.group(2) or "").lower()
    try:
        value = float(num)
    except ValueError:
        return None
    if unit == "billion":
        value *= 1000.0
    elif not unit:
        # bare dollar amount: per-share prices are not amounts — only keep large aggregates as millions
        if value < 1_000_000:
            return None
        value = value / 1_000_000.0
    return round(value, 2)


def _spans_for_doc(doc: dict, pages_by_doc: dict, turns_by_doc: dict, caps: dict) -> list[dict]:
    """Return text spans to scan for one document (first N pages; transcript turns for transcripts)."""
    spans: list[dict] = []
    doc_id = doc.get("id")
    pages = sorted(pages_by_doc.get(doc_id, []), key=lambda p: _page_num(p.get("page_no")))
    max_pages = int(caps.get("pages_per_doc", 12))
    for page in pages[:max_pages]:
        text = page.get("page_content") or ""
        if not text.strip():
            continue
        acc = page.get("accession_number")
        locator = f"{acc}:{page.get('page_no')}" if acc else f"{doc_id}:{page.get('page_no')}"
        spans.append({
            "kind": "page",
            "text": text,
            "locator": locator,
            "source": f"pipeline.src_silver_pages/{locator}",
            "page_no": page.get("page_no"),
            "accession_number": acc,
        })
    if (doc.get("form_type") or "") == "earnings_call_transcript":
        for turn in sorted(turns_by_doc.get(doc_id, []), key=lambda t: t.get("turn_index") or 0):
            text = turn.get("span_text") or ""
            if not text.strip():
                continue
            citation = turn.get("citation_id") or doc.get("citation_id") or ""
            locator = f"{citation}#turn{turn.get('turn_index')}"
            spans.append({
                "kind": "turn",
                "text": text,
                "locator": locator,
                "source": f"pipeline.transcript_turns/{locator}",
                "page_no": None,
                "accession_number": None,
            })
    return spans


def _prompt_sha() -> str:
    payload = "\n".join(f"{r.group}|{r.code}|{r.pattern.pattern}" for r in RULES)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _quote_sha(quote: str) -> str:
    return hashlib.sha256(quote.encode("utf-8")).hexdigest()[:16]


def _fact_event(pin: dict, ticker: str) -> dict:
    group = pin["group"]
    code = pin["code"]
    filing_date = pin.get("filing_date") or ""
    deal = f"{ticker}-D1" if group == "D" else ""
    stage = {
        "B": "financing", "C": "bd", "D": "ma",
        "A": {"IND": "4.1", "IND_OK": "4.2", "SUB": "6.5", "RECEIPT": "6.6",
              "ACCEPT": "6.7", "ADCOM": "6.8", "APPROVAL": "6.10", "CRL": "6.10"}.get(code, ""),
    }.get(group, "")
    note = f"text extraction ({pin.get('model', 'rules-v1')}); {pin.get('citation_id') or pin.get('doc_id')}"
    return {
        "group": group,
        "project": "",
        "stage": stage,
        "code": code,
        "label": pin.get("label") or code,
        "phase": "",
        "actual": pin.get("actual") or "",
        "actualText": "",
        "announcement": filing_date,
        "timeET": "",
        "target": "",
        "round": 0,
        "deal": deal,
        "netM": pin.get("netM"),
        "cashM": pin.get("cashM"),
        "note": note,
        "source": pin.get("source") or "",
        "evidence": {
            "source_kind": "text_extraction",
            "field": "quote",
            "value": pin.get("quote"),
            "locator": pin.get("locator") or "",
            "quote": pin.get("quote"),
        },
        "_ticker": ticker,
        "_section": group,
    }


def _build_pin(ticker: str, doc: dict, rule: Rule, quote: str, span: dict, as_of: str,
               netM: float | None, cashM: float | None) -> dict:
    return {
        "doc_id": doc.get("id") or "",
        "quote_sha": _quote_sha(quote),
        "prompt_version": config.EXTRACTION_CAPS["prompt_version"],
        "group": rule.group,
        "code": rule.code,
        "label": rule.label,
        "actual": "",
        "announcement": doc.get("filing_date") or "",
        "netM": netM,
        "cashM": cashM,
        "quote": quote,
        "locator": span["locator"],
        "source": span["source"],
        "model": "rules-v1",
        "prompt_sha": _prompt_sha(),
        "created_at": as_of,
        "ticker": ticker,
        "filing_date": doc.get("filing_date") or "",
        "citation_id": doc.get("citation_id") or "",
    }


def run_extraction(
    ticker: str,
    docs: list[dict],
    pages_by_doc: dict[str, list[dict]],
    turns_by_doc: dict[str, list[dict]],
    candidates: dict[str, list[str]],
    as_of: str,
    *,
    pins: list[dict] | None = None,
    offline: bool = False,
    no_extract: bool = False,
) -> dict[str, Any]:
    """Run rule extraction (first pass) or replay the pins.

    Returns {"facts": [...], "events": [...], "pins": [...], "pending": [...], "mode": ...}.
    """
    result: dict[str, Any] = {"facts": [], "events": [], "pins": list(pins or []), "pending": [], "mode": "skipped"}
    if no_extract:
        return result

    docs_by_id = {d.get("id"): d for d in docs if d.get("id")}
    # doc -> groups it is a candidate for
    doc_groups: dict[str, set[str]] = {}
    for group, ids in candidates.items():
        for doc_id in ids:
            if doc_id in docs_by_id:
                doc_groups.setdefault(doc_id, set()).add(group)

    if pins is not None:
        # ---- replay path ---------------------------------------------------
        result["mode"] = "replay"
        for pin in sorted(pins, key=lambda p: (p.get("doc_id", ""), p.get("quote_sha", ""), p.get("prompt_version", ""))):
            doc = docs_by_id.get(pin.get("doc_id"))
            if doc is None:
                result["pending"].append({"type": "verification_scope", "ticker": ticker, "field": "extraction",
                                          "detail": f"pinned doc missing: {pin.get('doc_id')}"})
                continue
            spans = _spans_for_doc(doc, pages_by_doc, turns_by_doc, config.EXTRACTION_CAPS)
            quote = pin.get("quote") or ""
            if any(quote and quote in s["text"] for s in spans):
                result["facts"].append(pin)
            else:
                result["pending"].append({
                    "type": "source_conflict", "ticker": ticker, "field": "quote",
                    "detail": f"pinned quote not found in source text (doc {pin.get('doc_id')})",
                })
        result["events"] = [_fact_event(p, ticker) for p in result["facts"]]
        return result

    # ---- rule extraction (first pass) -------------------------------------
    result["mode"] = "rules"
    caps = config.EXTRACTION_CAPS
    docs_sorted = sorted(docs, key=lambda d: (d.get("filing_date") or "", d.get("citation_id") or "", d.get("id") or ""))
    asset_dates = sorted(
        d["filing_date"] for d in docs
        if "asset_transaction_2_01" in (d.get("secondary_labels") or []) and d.get("filing_date")
    )
    first_asset = asset_dates[0] if asset_dates else None
    if first_asset is None:
        # SLNO-style filings: the merger agreement 8-K carries material_agreement_1_01 (not
        # asset_transaction_2_01) — detect the first merger-announcement doc from its text.
        ma_ann_pat = next(r.pattern for r in RULES_BY_GROUP.get("D", []) if r.code == "MA_ANN")
        for d in docs_sorted:
            if "D" not in doc_groups.get(d.get("id"), set()):
                continue
            spans0 = _spans_for_doc(d, pages_by_doc, turns_by_doc, caps)
            if any(ma_ann_pat.search(sp["text"]) for sp in spans0):
                first_asset = d.get("filing_date")
                break
    if first_asset:
        # every later 8-K is a D candidate (bare current_report/8-K merger-step documents)
        for d in docs_sorted:
            if (d.get("form_type") == "8-K") and (d.get("filing_date") or "") > first_asset and d.get("id"):
                doc_groups.setdefault(d["id"], set()).add("D")

    pins_out: list[dict] = []
    seen_codes: dict[str, int] = {}
    for doc in docs_sorted:
        doc_id = doc.get("id")
        groups = doc_groups.get(doc_id)
        if not groups:
            continue
        is_first_asset = bool(first_asset) and (doc.get("filing_date") == first_asset) and \
            ("asset_transaction_2_01" in (doc.get("secondary_labels") or [])
             or "D" in (doc_groups.get(doc.get("id")) or set()))
        post_asset = bool(first_asset) and (doc.get("filing_date") or "") > first_asset
        spans = _spans_for_doc(doc, pages_by_doc, turns_by_doc, caps)
        if not spans:
            continue
        for cand_group in sorted(groups):
            rule_group = "A" if cand_group == "A3" else cand_group
            for rule in RULES_BY_GROUP.get(rule_group, []):
                if rule.scope == "first_asset" and not is_first_asset:
                    continue
                if rule.scope == "post_asset" and not post_asset:
                    continue
                if rule.scope == "any" and rule_group == "D" and not (post_asset or is_first_asset):
                    continue
                key_counter = f"{rule_group}:{rule.code}"
                if seen_codes.get(key_counter, 0) >= 6:
                    continue
                found = False
                for span in spans:
                    m = rule.pattern.search(span["text"])
                    if not m:
                        continue
                    quote = _quote_of(span["text"], m.start(), m.end())
                    if not quote or quote not in span["text"]:
                        continue
                    net_m = None
                    cash_m = None
                    if rule_group == "B":
                        net_m = _money_millions(NET_PROCEEDS_RE.search(quote))
                    elif rule_group == "C":
                        cash_m = _money_millions(CASH_RE.search(quote))
                    pin = _build_pin(ticker, doc, rule, quote, span, as_of, net_m, cash_m)
                    pins_out.append(pin)
                    seen_codes[key_counter] = seen_codes.get(key_counter, 0) + 1
                    found = True
                    break
                if found:
                    continue

    # dedupe by (doc_id, quote_sha, prompt_version) and sort deterministically
    seen: set[tuple] = set()
    unique_pins: list[dict] = []
    for p in sorted(pins_out, key=lambda x: (x["doc_id"], x["quote_sha"], x["prompt_version"], x["group"], x["code"])):
        key = (p["doc_id"], p["quote_sha"], p["prompt_version"])
        if key in seen:
            continue
        seen.add(key)
        unique_pins.append(p)
    result["pins"] = unique_pins
    result["facts"] = unique_pins
    result["events"] = [_fact_event(p, ticker) for p in unique_pins]
    return result
