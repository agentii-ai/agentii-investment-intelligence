"""Deterministic page resolution for spec 041 citation links (no LLM / agentic search).

The 055 `company_lifecycle` derivation resolves citation pages from the MCP tool responses
(`search_documents` / `read_source_pages`, `search_transcript_turns`) and the pinned extraction locators. An event's citation link points at the cited silver page (`page{N}`), resolved
in this order — all from platform data, never guessed:

1. explicit page in the evidence locator (`accession:pageN`, e.g. text-extraction quotes);
2. verbatim quote match inside the cited document's silver pages (`src_silver_pages.page_content`);
3. event-type keyword locator inside the cited document's silver pages (8-K earnings → `Item 2.02` /
   `Results of Operations and Financial Condition`; M&A → `Item 1.01` / merger agreement; financing →
   underwriting / purchase agreement / offering pricing);
4. fallback `page1` (e.g. a 10-K / 10-Q filing-date event is the cover page; transcripts open at page1).
"""

from __future__ import annotations

import re
from typing import Any

_CITE_RE = re.compile(r"\b((?:sec|ect|fda|ref)\d+)\b", re.IGNORECASE)
_PAGE_RE = re.compile(r":?page\s*(\d+)", re.IGNORECASE)


def page_num(page_no: Any) -> int:
    m = re.search(r"(\d+)", str(page_no or ""))
    return int(m.group(1)) if m else 0


def _norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _sorted_pages(rows: list[dict]) -> list[tuple[int, str]]:
    out = [(page_num(p.get("page_no")), _norm(p.get("page_content"))) for p in rows]
    out.sort(key=lambda item: item[0])
    return out


def _pages_for_citation(docs: list[dict], pages_by_doc: dict[str, list[dict]], citation_id: str) -> list[tuple[int, str]]:
    rows: list[dict] = []
    for d in docs:
        if (d.get("citation_id") or "").lower() == citation_id:
            doc_id = str(d.get("id") or d.get("document_id") or "")
            rows.extend(pages_by_doc.get(doc_id) or [])
    return _sorted_pages(rows)


def _keyword_search(content: list[tuple[int, str]], keyword_groups: tuple[tuple[str, ...], ...]) -> int | None:
    lowered = [(n, txt.lower()) for n, txt in content]
    for group in keyword_groups:
        for kw in group:
            for num, txt in lowered:
                if kw in txt:
                    return num
    return None


def resolve_page(ev: dict, pages: list[tuple[int, str]]) -> int:
    evi = ev.get("evidence") or {}
    # 1. explicit page in evidence locator (text-extraction facts carry accession:pageN)
    for blob in (evi.get("locator") or "", ev.get("note") or ""):
        m = _PAGE_RE.search(str(blob))
        if m:
            return int(m.group(1))
    if not pages:
        return 1
    # 2. verbatim quote match in the cited document's silver pages
    quote = _norm(evi.get("quote") or "")
    if quote:
        probe = quote[:120]
        for num, txt in pages:
            if probe and probe in txt:
                return num or 1
    # 3. event-type keyword locator
    code = (ev.get("code") or "").upper()
    group = ev.get("group") or ""
    label = str(ev.get("label") or "").lower()
    note = str(ev.get("note") or "").lower()
    if code == "EARNINGS" or (group == "Q" and ("earnings" in label or "earnings" in note)):
        num = _keyword_search(pages, (
            ("item 2.02", "results of operations and financial condition", "results of operations"),
            ("financial results for", "reports financial results", "announces financial results",
             "financial results and"),
            ("exhibit 99.1",),
        ))
        if num:
            return num
    if group == "D" or code in ("MA_ANN", "MA_VOTE", "MA_CLOSE"):
        num = _keyword_search(pages, (
            ("item 1.01", "agreement and plan of merger", "merger agreement"),
            ("completion of the merger", "merger became effective", "consummation of the merger"),
        ))
        if num:
            return num
    if group == "B" or code in ("PRICE", "CLOSE", "SHOE", "ATM", "ANN"):
        num = _keyword_search(pages, (
            ("underwriting agreement", "securities purchase agreement", "pricing of the offering",
             "pricing of the"),
            ("public offering", "private placement"),
        ))
        if num:
            return num
    if group == "C":
        num = _keyword_search(pages, (
            ("license agreement", "collaboration agreement", "milestone payment"),
        ))
        if num:
            return num
    # 4. cover page / opening page
    return 1


def build_page_map(events: list[dict], docs: list[dict],
                   pages_by_doc: dict[str, list[dict]]) -> dict[tuple[str, str], int]:
    """Resolve (event_id, citation_id) → silver page number from platform documents + silver pages."""
    out: dict[tuple[str, str], int] = {}
    for ev in events:
        evi = ev.get("evidence") or {}
        blob = " ".join(str(x or "") for x in (ev.get("source"), ev.get("note"), evi.get("locator")))
        tokens: list[str] = []
        for tok in _CITE_RE.findall(blob.lower()):
            if tok not in tokens:
                tokens.append(tok)
        if not tokens:
            continue
        eid = ev.get("id") or ""
        for tok in tokens:
            pages = _pages_for_citation(docs, pages_by_doc, tok)
            out[(eid, tok)] = resolve_page(ev, pages)
    return out
