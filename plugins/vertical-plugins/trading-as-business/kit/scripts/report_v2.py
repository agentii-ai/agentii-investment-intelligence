#!/usr/bin/env python3
"""report_v2.py — the spec 072 portrait pipeline.

The legacy `synthesize_report.assemble` path is preserved for theses without a
`report/report.json` declaration. A declared thesis takes this path:

    report/report.json      type + format declaration (no default)
    report/outline.md        Q94 outline (report)
    report/body.html         authored chapters + exhibits
    report/front-matter.json authored LAST; body_hash pinned
    report/manifest.json     written here

The gates are deterministic. The LLM owns the narrative; this module owns the
contract, the cover fill, the TOC, the page chrome, the disclaimer tail and the
manifest. Every failure names the page/artifact and the remedy.
"""
from __future__ import annotations

import base64
import hashlib
import html as _html
import json
import re
import html.parser as _htmlparser
import sys
from datetime import datetime, timezone
from pathlib import Path

import synthesize_report as sr
import report_types as rt
import view_pages as vp

ROOT = sr.ROOT
DESIGN_TOKENS = ROOT / "plugins" / "vertical-plugins" / "scenarios" / "templates" / "design-tokens.json"
TOC_PLACEHOLDER = "<!-- TOC_PAGE -->"

_LABEL_HEADS = {
    "overview", "analysis", "summary", "background", "introduction", "appendix",
    "details", "evidence", "company", "ticker", "executive summary",
    "contents", "method", "methodology", "market overview", "key takeaways",
    "investment implications", "what would change",
}
_NUMBER_RE = re.compile(r"\$?\d[\d,.]*\s*%?")
_STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is",
         "are", "was", "were", "by", "with", "as", "at", "from", "that", "this"}


class StaleFrontMatterError(ValueError):
    """The body changed after the front matter was pinned (exit 4)."""


class FrontMatterError(ValueError):
    """The front-matter record is missing, stale or inconsistent."""


def body_file(thesis: Path) -> Path:
    """The authored body: `body.html`, with legacy `content.html` as a shim.

    Spec 072 T039 keeps the old artifact readable during migration, but the
    front-matter record is still mandatory — a legacy content.html without a
    pinned front matter is refused, never assembled silently.
    """
    body = thesis / "report" / "body.html"
    if body.is_file():
        return body
    legacy = thesis / "report" / "content.html"
    if legacy.is_file():
        return legacy
    return body


def body_hash(thesis: Path) -> str:
    return hashlib.sha256(body_file(thesis).read_bytes()).hexdigest()


def front_matter_hash(thesis: Path) -> str:
    p = thesis / "report" / "front-matter.json"
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_front_matter(thesis: Path) -> dict:
    p = thesis / "report" / "front-matter.json"
    if not p.is_file():
        raise FrontMatterError(
            "report/front-matter.json not found. The front matter is authored LAST, "
            "after report/body.html is final. Minimum: {body_hash, title, lede, "
            "key_takeaways:[{text, anchor}], whats_changed:[]}.")
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise FrontMatterError(f"{p}: not valid JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise FrontMatterError(f"{p}: must be a JSON object")
    return doc


def _sections(content: str):
    return re.findall(r'<section\b([^>]*)>(.*?)</section>', content, re.S | re.I)


def _attr(attrs: str, name: str) -> str | None:
    m = re.search(rf'\b{re.escape(name)}\s*=\s*(["\'])(.*?)\1', attrs, re.S | re.I)
    return m.group(2).strip() if m else None


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


def _words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def _chapter_pages(content: str) -> list[tuple[str, str, str]]:
    out = []
    for attrs, body in _sections(content):
        if "page" not in (attrs.lower()):  # sections in the authored body are pages
            continue
        cid = _attr(attrs, "data-chapter")
        if cid:
            out.append((cid, attrs, body))
    return out


def _norm_tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP}


# ── gates ────────────────────────────────────────────────────────────────────

def gate_chapters(content: str, type_def: dict) -> list[str]:
    problems: list[str] = []
    pages = _chapter_pages(content)
    if not pages:
        return ["no page carries data-chapter; a report is organised into chapters "
                "(FR-030)"]
    all_pages = [a for a, b in _sections(content)
                 if "page" in a.lower()]
    if len(pages) != len(all_pages):
        unassigned = len(all_pages) - len(pages)
        problems.append(f"{unassigned} body page(s) carry no data-chapter — every "
                        f"page belongs to exactly one chapter (FR-030)")

    # Required chapters in skeleton order; template-owned chapters are checked on
    # the assembled output, not the authored body.
    seq: list[str] = []
    for cid, _attrs, _body in pages:
        if not seq or seq[-1] != cid:
            seq.append(cid)
    for cid in seq:
        if seq.count(cid) > 1:
            problems.append(f"chapter '{cid}' is split into non-consecutive blocks")
    required = [c["id"] for c in type_def.get("chapter_skeleton", [])
                if c.get("required") and not c.get("template_owned")
                and c["id"] != "front_matter"]
    pos = 0
    for cid in required:
        if cid in seq:
            idx = seq.index(cid)
            if idx < pos:
                problems.append(f"required chapter '{cid}' is out of order")
            pos = max(pos, idx)
        else:
            problems.append(f"required chapter '{cid}' is missing (FR-004)")

    # One opener per chapter; 2–4 pillars; every pillar has evidence.
    by_chapter: dict[str, list[str]] = {}
    placeholders: dict[str, str] = {}
    for cid, attrs, body in pages:
        by_chapter.setdefault(cid, []).append(body)
        reason = _attr(attrs, "data-placeholder")
        if reason is not None:
            placeholders[cid] = reason.strip()
    for cid, reason in placeholders.items():
        if not reason:
            problems.append(f"chapter '{cid}' is a placeholder with no reason — a "
                            f"required chapter may be deferred only with an explicit "
                            f"reason (FR-004)")
    # `min`/`max` on a skeleton entry bound its PAGE count (thematic's evidence
    # chapter is 2–5 pages, not 2–5 differently-named chapters).
    skeleton = {c["id"]: c for c in type_def.get("chapter_skeleton", [])}
    for cid, bodies in by_chapter.items():
        if cid in placeholders:
            continue  # a deferral is one page by construction
        spec = skeleton.get(cid) or {}
        lo, hi = spec.get("min"), spec.get("max")
        if lo is not None and len(bodies) < int(lo):
            problems.append(f"chapter '{cid}' has {len(bodies)} page(s); the type "
                            f"requires at least {lo} (FR-004)")
        if hi is not None and len(bodies) > int(hi):
            problems.append(f"chapter '{cid}' has {len(bodies)} page(s); the type "
                            f"allows at most {hi} (FR-004)")
    headings: list[tuple[str, str]] = []
    for cid, bodies in by_chapter.items():
        if cid in placeholders:
            continue  # an explicit placeholder is a deferral, not an argument
        openers = [b for b in bodies if "data-chapter-heading" in b]
        if len(openers) != 1:
            problems.append(f"chapter '{cid}' has {len(openers)} openers; exactly one "
                            f"is required (FR-032)")
            continue
        opener = openers[0]
        m = re.search(r'<[^>]*data-chapter-heading[^>]*>(.*?)</', opener, re.S | re.I)
        head = _text(m.group(1)) if m else ""
        if not head:
            problems.append(f"chapter '{cid}' has an empty data-chapter-heading")
            continue
        headings.append((cid, head))
        if _words(head) > 30:
            problems.append(f"chapter '{cid}' heading is {_words(head)} words; the "
                            f"limit is 30 (FR-031)")
        if (head.lower().strip(" .:") in _LABEL_HEADS
                or re.fullmatch(r"[A-Z]{1,5}", head)):
            problems.append(f"chapter '{cid}' heading is a label, not a claim: "
                            f"{head!r} — it must state a conclusion (FR-031)")
        if re.search(r"[.!?]\s+[A-Z]", head):
            problems.append(f"chapter '{cid}' heading carries more than one "
                            f"sentence; it is ONE conclusion (FR-031)")
        pillars = re.findall(r'<li[^>]*data-pillar[^>]*>(.*?)</li>', opener, re.S | re.I)
        if not 2 <= len(pillars) <= 4:
            problems.append(f"chapter '{cid}' has {len(pillars)} pillars; 2–4 are "
                            f"required (FR-032)")
        for i, p in enumerate(pillars, 1):
            if _words(_text(p)) < 5:
                problems.append(f"chapter '{cid}' pillar {i} is a label, not a "
                                f"claim — it needs a subject and a consequence "
                                f"(FR-032)")
            if not re.search(r'agentii\.ai/v/|Exhibit\s+\d+|data-evidence|'
                             r'\b(?:sec|ect)\d+/', p, re.I):
                problems.append(f"chapter '{cid}' pillar {i} has no resolvable "
                                f"evidence (FR-033)")
        if not any("chapter-implication" in b or "data-implication" in b
                   for b in bodies):
            if cid not in {"change_digest", "exhibits_by_category", "coverage_notes",
                           "coverage_and_method", "methodology", "method"}:
                problems.append(f"chapter '{cid}' has no investment implication "
                                f"(FR-037)")
    # Duplicate/near-duplicate chapter headings.
    for i in range(len(headings)):
        for j in range(i + 1, len(headings)):
            a, b = _norm_tokens(headings[i][1]), _norm_tokens(headings[j][1])
            if a and b and len(a & b) / len(a | b) >= 0.8:
                problems.append(
                    f"chapters '{headings[i][0]}' and '{headings[j][0]}' assert the "
                    f"same conclusion (near-duplicate headings, FR-034)")
    return problems


def gate_outline_body_mapping(thesis: Path, body: str) -> list[str]:
    """FR-038: every chapter in the body is declared in the outline."""
    outline_path = thesis / "report" / "outline.md"
    if not outline_path.is_file():
        return []  # gate_outline owns the missing-outline finding
    outline = outline_path.read_text(encoding="utf-8")
    chapters = {cid for cid, _a, _b in _chapter_pages(body)}
    missing = sorted(cid for cid in chapters if cid not in outline)
    return [f"chapter '{cid}' appears in the body but not in report/outline.md — "
            f"every chapter declares its pages in the outline (FR-038)"
            for cid in missing]


def gate_type_specific(content: str, type_def: dict) -> list[str]:
    """FR-008: the type's own normative structure, beyond the shared chapter model."""
    problems: list[str] = []
    categories = type_def.get("change_categories") or []
    if categories:
        chapter_html = " ".join(body for cid, _a, body in _chapter_pages(content)
                                if cid == "exhibits_by_category")
        if not chapter_html.strip():
            problems.append("tracker has no 'exhibits_by_category' chapter — the 11 "
                            "fixed change categories are the type's structure "
                            "(FR-008)")
        else:
            found: list[tuple[str, re.Match]] = []
            for cat in categories:
                m = re.search(rf"\b{re.escape(str(cat))}\b", chapter_html, re.I)
                if not m:
                    problems.append(f"tracker change category '{cat}' is missing "
                                    f"from the category exhibits (FR-008)")
                else:
                    found.append((str(cat), m))
            positions = [m.start() for _c, m in found]
            if positions != sorted(positions):
                problems.append("tracker change categories are out of order; they "
                                "follow the fixed sequence new → … → downsized "
                                "(FR-008)")
            # FR-040: one exhibit per non-empty category; an empty category
            # carries the playbook's explicit placeholder instead.
            for i, (cat, m) in enumerate(found):
                end = found[i + 1][1].start() if i + 1 < len(found) else len(chapter_html)
                segment = chapter_html[m.start():end]
                has_exhibit = bool(re.search(
                    r"<(?:figure|table)\b[^>]*\bdata-exhibit(?:\s|=|>)",
                    segment, re.I))
                has_placeholder = bool(re.search(
                    r"no changes? this period|no change this period",
                    segment, re.I))
                if not has_exhibit and not has_placeholder:
                    problems.append(
                        f"tracker category '{cat}' has neither an exhibit nor the "
                        f"explicit placeholder 'No changes this period.' (FR-040)")
    if type_def.get("share_definition_required"):
        share_pages = [(cid, body) for cid, _a, body in _chapter_pages(content)
                       if cid in ("share_tables", "segment_deep_dives")]
        for cid, body in share_pages:
            blocks = list(re.finditer(
                r'<figure\b[^>]*\bdata-exhibit(?:\s|=|>)[^>]*>.*?</figure>',
                body, re.S | re.I))
            blocks += list(re.finditer(
                r'<table\b[^>]*\bdata-exhibit(?:\s|=|>)[^>]*>.*?</table>',
                body, re.S | re.I))
            for m in blocks:
                attrs = m.group(0)[:m.group(0).find(">") + 1]
                wording = " ".join(re.findall(
                    r'data-exhibit-(?:title|takeaway|source)="([^"]*)"',
                    attrs, re.I))
                has_def = re.search(
                    r"share\s+(?:definition|defined|calculated|of)|defined as|"
                    r"share\s*=|%\s*of\s+(?:total|revenue|units)", wording, re.I)
                if not has_def:
                    problems.append(f"market_share exhibit in '{cid}' does not state "
                                    f"its share definition (FR-008): "
                                    f"{wording[:70]!r}")
    return problems


def gate_process_metadata(content: str) -> list[str]:
    problems: list[str] = []
    method_chapters = {"coverage_and_method", "coverage_notes", "method",
                       "data_quality", "methodology"}
    for cid, _attrs, body in _chapter_pages(content):
        if cid in method_chapters:
            continue
        text = _text(body)
        patterns = {
            r"\bartifact(s)?\s+count": "artifact count",
            r"\btask(s)?\s+count": "task count",
            r"\btoken(s)?\s+count": "token count",
            r"\bretrieval\s+(?:log|trace|count|summary)\b": "retrieval log",
            r"\brun[ _-]?id\b": "run id",
            r"\bmetric\s*=": "raw metric= block",
            r"\bthreshold\s*=": "raw threshold= block",
            r"\bfalsifier\s*[:=]": "raw falsifier block",
        }
        for rx, label in patterns.items():
            if re.search(rx, text, re.I):
                problems.append(f"chapter '{cid}' carries reader-facing process "
                                f"metadata ({label}); move it to coverage_and_method "
                                f"or remove it (FR-035)")
    return problems


def gate_exhibits(content: str, type_def: dict) -> list[str]:
    problems: list[str] = []
    figures = re.findall(
        r'<(figure|table)\b([^>]*\bdata-exhibit(?:\s|=|>)[^>]*)>', content, re.I)
    for i, (tag, attrs) in enumerate(figures, 1):
        for name in ("data-exhibit-title", "data-exhibit-takeaway",
                     "data-exhibit-source", "data-exhibit-units",
                     "data-exhibit-period"):
            if not _attr(attrs, name):
                problems.append(f"exhibit {i} is missing {name} (FR-041)")
        takeaway = _attr(attrs, "data-exhibit-takeaway") or ""
        if takeaway and (_words(takeaway) < 6
                         or not re.search(r"[A-Za-z]{3}", takeaway)):
            problems.append(f"exhibit {i}'s takeaway is a label or a value, not an "
                            f"interpretation (FR-041)")
    floor = int(type_def.get("exhibit_floor") or 0)
    if len(figures) < floor:
        problems.append(f"the report carries {len(figures)} exhibits; the type "
                        f"requires at least {floor} (FR-040)")
    if (floor == 0 and not figures and type_def.get("text_only_allowed")
            and not re.search(r"\btext[- ]only\b|\bno exhibits?\b|"
                              r"\bwithout (?:a )?(?:chart|table|exhibit)",
                              content, re.I)):
        problems.append("this type may be text-only, but a report with no exhibit "
                        "must state why (FR-040)")
    # Every quantitative chapter carries at least one numbered exhibit. A chapter
    # is quantitative when it presents a table or a chart; a table that is not an
    # exhibit has no takeaway/source/units/period and is exactly the raw dump
    # FR-040 exists to stop.
    for cid, attrs, body in _chapter_pages(content):
        if _attr(attrs, "data-placeholder") is not None:
            continue
        quantitative = bool(re.search(r"<table\b|\bdata-chart\s*=", body, re.I))
        has_exhibit = bool(re.search(r"\bdata-exhibit(?:\s|=|>)", body))
        if (cid.startswith("evidence") or quantitative) and not has_exhibit:
            problems.append(f"quantitative chapter '{cid}' carries no numbered "
                            f"exhibit — wrap its tables/charts in "
                            f"<figure data-exhibit> with takeaway/source/units/period "
                            f"(FR-040)")
    return problems


def gate_exhibit_provenance(content: str, thesis: Path) -> list[str]:
    """FR-042: exhibit values come from the pack, metrics, or a stated derivation.

    A table of numbers that appears nowhere in the source bundle is fabricated
    evidence, and a report that prints it is doing the one thing the pack exists
    to prevent. `derived`/`calculated` in the exhibit's own wording is the
    escape hatch for a delta or a share, and it is deliberately visible to the
    reader rather than a silent exemption.
    """
    pack = sr.pack_text(thesis)
    metrics_path = thesis / "report" / "metrics.json"
    metrics = metrics_path.read_text(encoding="utf-8") if metrics_path.is_file() else ""
    prior = thesis / "report" / "prior-period.json"
    if prior.is_file():
        metrics += prior.read_text(encoding="utf-8")
    allowed = re.sub(r"[\s,$%]", "", pack + metrics)
    problems: list[str] = []
    blocks = list(re.finditer(
        r'<figure\b[^>]*\bdata-exhibit(?:\s|=|>)[^>]*>.*?</figure>',
        content, re.S | re.I))
    blocks += list(re.finditer(
        r'<table\b[^>]*\bdata-exhibit(?:\s|=|>)[^>]*>.*?</table>',
        content, re.S | re.I))
    for m in blocks:
        block = m.group(0)
        attrs = block[:block.find(">") + 1]
        wording = " ".join(re.findall(
            r'data-exhibit-(?:title|takeaway|source)="([^"]*)"', attrs, re.I))
        if re.search(r"derived|calculated|computed|implied|estimate", wording, re.I):
            continue
        title = _attr(attrs, "data-exhibit-title") or "exhibit"
        for table in re.finditer(r"<table\b.*?</table>", block, re.S | re.I):
            nums = _num_tokens(_text(table.group(0)))
            missing = [n for n in nums
                       if n not in allowed and not re.fullmatch(r"(?:19|20)\d{2}", n)]
            if missing:
                problems.append(f"exhibit {title!r} carries values absent from the "
                                f"pack/metrics: {missing[:6]} — cite the source or "
                                f"mark the exhibit as derived (FR-042)")
                break
    return problems


def _renumber_exhibits(content: str) -> str:
    """Number exhibits in appearance order, attribute AND caption together.

    The caption is what the reader sees, so renumbering only the data attribute
    would leave 'Exhibit 5' over the sixth table. Both move in one pass.
    """
    n = 0

    def repl(m):
        nonlocal n
        n += 1
        block = m.group(0)
        open_end = block.find(">") + 1
        start, rest = block[:open_end], block[open_end:]
        start = re.sub(r'\bdata-exhibit(\s*=\s*(["\']).*?\2)?',
                       f'data-exhibit="{n}"', start, count=1)
        rest = re.sub(r'Exhibit\s+\d+', f'Exhibit {n}', rest, count=1, flags=re.I)
        return start + rest

    return re.sub(r'<(figure|table)\b[^>]*\bdata-exhibit\b[^>]*>.*?</\1\s*>', repl,
                  content, flags=re.S | re.I)


def _resolve_anchors(content: str, start_page: int) -> dict:
    """Build stable-id → final page maps for chapter/exhibit/heading anchors."""
    chapter: dict[str, int] = {}
    exhibit: dict[str, int] = {}
    heading: dict[str, int] = {}
    for attrs, body in _sections(content):
        page = _attr(attrs, "data-report-page")
        if not page:
            continue
        n = int(page)
        cid = _attr(attrs, "data-chapter")
        if cid and cid not in chapter:
            chapter[cid] = n
        for num in re.findall(r'data-exhibit="(\d+)"', body):
            exhibit.setdefault(num, n)
        for hid in re.findall(r'\bid="([^"]+)"', body):
            heading.setdefault(hid, n)
    return {"chapter": chapter, "exhibit": exhibit, "heading": heading}


def _num_tokens(text: str) -> list[str]:
    out = []
    for raw in _NUMBER_RE.findall(text):
        norm = re.sub(r"[\s,$%]", "", raw)
        if norm and norm not in out:
            out.append(norm)
    return out


def gate_front_matter(front: dict, body: str, pages_html: str,
                      start_page: int) -> list[str]:
    problems: list[str] = []
    if front.get("body_hash") != body_hash_from_text(body):
        problems.append("front-matter body_hash does not match report/body.html — "
                        "the summary is stale; re-author report/front-matter.json")
    lede = str(front.get("lede") or "")
    if not lede:
        problems.append("front matter has no lede (FR-011)")
    elif _words(lede) > 90:
        problems.append(f"lede is {_words(lede)} words; the limit is 90 (FR-011)")
    if lede:
        # FR-025: the lede compresses the body; it may not introduce evidence the
        # body never states. Stem matching keeps paraphrase from reading as new
        # evidence while still catching a new entity or metric.
        body_words = _norm_tokens(_text(body))
        lede_words = {w for w in _norm_tokens(lede) if not w.isdigit()}
        def present(word: str) -> bool:
            stem = word[:5]
            return any(b == word or (len(stem) >= 4 and b.startswith(stem))
                       for b in body_words)
        missing = sorted(w for w in lede_words if not present(w))
        if lede_words and len(missing) / len(lede_words) > 0.5:
            problems.append(f"lede introduces terms absent from the body: "
                            f"{missing[:6]} — front matter may not add evidence "
                            f"(FR-025)")
    takeaways = front.get("key_takeaways")
    if not isinstance(takeaways, list) or not 3 <= len(takeaways) <= 5:
        problems.append(f"key_takeaways must contain 3–5 entries (got "
                        f"{len(takeaways) if isinstance(takeaways, list) else 'none'}) "
                        f"(FR-011)")
        takeaways = takeaways if isinstance(takeaways, list) else []
    anchors = _resolve_anchors(pages_html, start_page)
    page_text = {}
    for attrs, body_html in _sections(pages_html):
        p = _attr(attrs, "data-report-page")
        if p:
            page_text[int(p)] = _text(body_html)
    for i, t in enumerate(takeaways, 1):
        if not isinstance(t, dict):
            problems.append(f"takeaway {i} must be an object with text + anchor")
            continue
        text = str((t or {}).get("text") or "")
        if not text:
            problems.append(f"takeaway {i} is empty")
            continue
        if _words(text) > 30:
            problems.append(f"takeaway {i} is {_words(text)} words; the limit is 30")
        a = t.get("anchor") or {}
        if not isinstance(a, dict):
            problems.append(f"takeaway {i} anchor must be an object "
                            f"(chapter/exhibit/heading)")
            continue
        page = None
        if a.get("chapter_id"):
            page = anchors["chapter"].get(str(a["chapter_id"]))
        if page is None and a.get("exhibit") is not None:
            page = anchors["exhibit"].get(str(a["exhibit"]))
        if page is None and a.get("heading"):
            page = anchors["heading"].get(str(a["heading"]))
        if page is None:
            problems.append(f"takeaway {i} has no resolvable anchor (use chapter:<id>, "
                            f"exhibit:<n> or heading:<id>) (FR-022)")
            continue
        hay = page_text.get(page, "")
        for tok in _num_tokens(text):
            if tok and tok not in re.sub(r"[\s,$%]", "", hay):
                problems.append(f"takeaway {i} states {tok!r} but the anchored page "
                                f"{page} does not carry it (FR-022)")
        # FR-021/FR-022: the summary may compress the body, not add evidence to it.
        # Word overlap is the mechanical proxy: a takeaway whose vocabulary is
        # mostly absent from its own anchored page is carrying a claim the page
        # does not support.
        words = {w for w in _norm_tokens(text) if not w.isdigit()}
        hay_words = _norm_tokens(hay)

        def on_page(word: str) -> bool:
            # A summary paraphrases; treat a shared 5-character stem as the same
            # term so "narrows" matches "narrowing" without accepting a new noun.
            stem = word[:5]
            return any(h == word or (len(stem) >= 4 and h.startswith(stem))
                       for h in hay_words)

        missing = sorted(w for w in words if not on_page(w))
        if words and len(missing) / len(words) > 0.5:
            problems.append(f"takeaway {i} introduces terms absent from the anchored "
                            f"page {page}: {missing[:6]} — front matter may not add "
                            f"evidence (FR-022)")
    changes = front.get("whats_changed")
    if changes is not None and not isinstance(changes, list):
        problems.append("whats_changed must be a list of one-line changes")
    elif isinstance(changes, list) and not all(isinstance(x, str) for x in changes):
        problems.append("whats_changed entries must be strings")
    if re.search(r'class="[^"]*\btoc\b', body, re.I) or re.search(
            r'(?i)<h[12][^>]*>\s*contents\s*</h[12]>', body):
        problems.append("the contents are generated mechanically; a hand-authored "
                        "TOC in body.html is forbidden (FR-023)")
    return problems


def body_hash_from_text(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# ── cover ────────────────────────────────────────────────────────────────────

def _primary_ticker(facts: dict) -> tuple[str, str]:
    universe = facts.get("universe") or []
    if not universe:
        return "", ""
    best = universe[0]
    best_w = -1.0
    for t, w in universe:
        m = re.search(r"(\d+(?:\.\d+)?)\s*%", str(w))
        val = float(m.group(1)) if m else -1.0
        if val > best_w:
            best_w, best = val, (t, w)
    return best


def _logo(thesis: Path, ticker: str) -> tuple[str, str]:
    candidates = []
    for ext in ("svg", "png"):
        candidates.append(thesis / "report" / "assets" / f"logo.{ext}")
        if ticker:
            candidates.append(thesis / "report" / "assets" / f"{ticker}.{ext}")
            candidates.append(ROOT / "assets" / "logos" / f"{ticker}.{ext}")
    for p in candidates:
        if p.is_file():
            # The asset cap keeps a stray 20 MB PNG from being base64-inlined
            # into every deliverable; an over-cap asset falls through to the
            # wordmark rather than silently bloating the PDF.
            if p.stat().st_size > 512_000:
                continue
            raw = p.read_bytes()
            if p.suffix.lower() == ".svg":
                if b"<svg" not in raw[:500].lower():
                    raise ValueError(f"logo asset {p} is not a readable SVG")
                mime = "image/svg+xml"
            else:
                if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise ValueError(f"logo asset {p} is not a readable PNG")
                mime = "image/png"
            data = base64.b64encode(raw).decode("ascii")
            return (f'<img class="cover-logo" src="data:{mime};base64,{data}" alt="{_html.escape(ticker)} logo">',
                    str(p.relative_to(ROOT)) if ROOT in p.parents else str(p))
    return (f'<div class="cover-logo-wordmark">{_html.escape(ticker or "AGENTII")}</div>',
            "wordmark")


def _universe_html(facts: dict, limit: int = 40) -> str:
    universe = facts.get("universe") or []
    if not universe:
        return "<div>—</div>"
    if len(universe) > limit:
        shown = universe[:20]
        more = len(universe) - len(shown)
        extra = f"<div>and {more} more</div>"
    else:
        shown, extra = universe, ""
    return "".join(
        f"<div>{_html.escape(t)} <b>{_html.escape(str(w))}</b></div>"
        for t, w in shown) + extra


def _changes_html(front: dict) -> str:
    items = [str(x).strip() for x in (front.get("whats_changed") or []) if str(x).strip()]
    if not items:
        return ""
    lis = "".join(f"<li>{_html.escape(x)}</li>" for x in items)
    return f"<h2>What's Changed</h2><ul>{lis}</ul>"


def _takeaways_html(front: dict) -> str:
    items = front.get("key_takeaways") or []
    if not items:
        return ""
    lis = "".join(
        f"<li>{_html.escape(str((t or {}).get('text') or ''))}</li>"
        if isinstance(t, dict) else f"<li>{_html.escape(str(t))}</li>"
        for t in items)
    return f"<h2>Key Takeaways</h2><ul>{lis}</ul>"


def _toc_page(entries: list[tuple[int, str]], total: int, slug: str,
              thesis_num: str, facts: dict | None = None) -> str:
    # FR-017/FR-023: the contents are mechanical and every entry carries the
    # final page number, not just an anchor.
    lis = "".join(
        f'<li><a href="#page-{n}"><span class="toc-title">{_html.escape(t)}</span>'
        f'<span class="toc-pageno">{n:02d}</span></a></li>'
        for n, t in entries)
    # T034: the cover shows the top names plus "and N more"; the FULL list moves
    # to the contents page's universe block so no ticker is silently dropped.
    universe = (facts or {}).get("universe") or []
    universe_block = ""
    if len(universe) > 40:
        rows = "".join(
            f"<div>{_html.escape(str(t))} <b>{_html.escape(str(w))}</b></div>"
            for t, w in universe)
        universe_block = (f'<div class="toc-universe"><h2>Universe</h2>'
                          f'<div class="toc-universe-grid">{rows}</div></div>')
    return (f'<section class="page toc-page" data-report-page="2" id="page-2">'
            f'<div class="sheet-head"><span>AGENTII REPORT</span>'
            f'<span>CONTENTS</span></div>'
            f'<div class="reg reg-tl"></div><div class="reg reg-tr"></div>'
            f'<div class="reg reg-bl"></div><div class="reg reg-br"></div>'
            f'<h1>Contents</h1><div class="toc"><ol>{lis}</ol></div>'
            f'{universe_block}'
            f'<div class="sheet-foot"><span>{_html.escape(slug)}</span>'
            f'<span class="page-mark">02 / {total:02d}</span></div></section>')


def build_html_v2(thesis: Path, pages_html: str, front: dict, facts: dict,
                  type_def: dict, registry: dict, shash: str,
                  generated_at: str, *, overflow_method: str,
                  with_toc: bool, total: int) -> str:
    esc = _html.escape
    ticker, _w = _primary_ticker(facts)
    logo_html, logo_source = _logo(thesis, ticker)
    badge = str(type_def.get("badge") or "THESIS")
    rd = sr._readability(thesis)
    tokens = json.loads(DESIGN_TOKENS.read_text(encoding="utf-8"))
    token_css = (f":root{{--primary:{tokens['color']['primary']};"
                 f"--accent:{tokens['color']['accent']};"
                 f"--primary-foreground:{tokens['color']['primary_foreground']};"
                 f"--accent-foreground:{tokens['color']['accent_foreground']};"
                 f"--font-body:{tokens['font']['body']};"
                 f"--font-mono:{tokens['font']['mono']};"
                 f"--font-base:{tokens['font']['base_pt']}pt;"
                 f"--space-top:{tokens['spacing']['page_pad_top_mm']}mm;"
                 f"--space-side:{tokens['spacing']['page_pad_side_mm']}mm;"
                 f"--space-gutter:{tokens['spacing']['column_gutter_mm']}mm;}}")
    html = sr.TEMPLATE.read_text(encoding="utf-8")
    if sr.PAGES_COMMENT not in html:
        raise ValueError(f"template {sr.TEMPLATE} is missing the PAGES injection point")
    if TOC_PLACEHOLDER not in html:
        raise ValueError(f"template {sr.TEMPLATE} is missing the TOC injection point")
    html = html.replace("<title>Thesis Report</title>",
                        f"<title>{esc(front.get('title') or facts['name'])} — agentii Report</title>", 1)
    if "/* @design-tokens */" in html:
        html = html.replace("/* @design-tokens */", token_css, 1)
    else:
        html = html.replace("</style>", token_css + "</style>", 1)
    html = html.replace('<span id="cover-kicker" class="sec-kicker"></span>',
                        f'<span id="cover-kicker" class="sec-kicker">AGENTII REPORT · '
                        f'{esc(str(thesis.name).split("-", 1)[0])}</span>', 1)
    html = html.replace('<h1 id="cover-title">Thesis Report</h1>',
                        f'<h1 id="cover-title">{esc(front.get("title") or facts["name"])}</h1>', 1)
    html = html.replace('<p id="cover-claim" class="claim"></p>',
                        f'<p id="cover-claim" class="claim">{esc(front.get("lede") or facts.get("claim") or "")}</p>', 1)
    html = html.replace('<div class="cover-takeaways" id="cover-takeaways"></div>',
                        f'<div class="cover-takeaways" id="cover-takeaways">{_takeaways_html(front)}</div>', 1)
    html = html.replace('<div class="cover-changed" id="cover-changed"></div>',
                        f'<div class="cover-changed" id="cover-changed">{_changes_html(front)}</div>', 1)
    html = html.replace('<div class="cover-dateline" id="cover-dateline"></div>',
                        f'<div class="cover-dateline" id="cover-dateline">{esc(generated_at)}</div>', 1)
    html = html.replace('<div class="cover-sector" id="cover-sector">Research</div>',
                        f'<div class="cover-sector" id="cover-sector">{esc(facts.get("sector") or "Research | Global")}</div>', 1)
    html = html.replace('<div id="cover-logo"></div>', f'<div id="cover-logo">{logo_html}</div>', 1)
    html = html.replace('<div class="cover-company" id="cover-company"></div>',
                        f'<div class="cover-company" id="cover-company">{esc(facts.get("company") or ticker or facts["name"])}</div>', 1)
    html = html.replace('<div class="cover-ticker" id="cover-ticker"></div>',
                        f'<div class="cover-ticker" id="cover-ticker">{esc(ticker)}</div>', 1)
    html = html.replace('<span class="cover-badge" id="cover-badge">THESIS</span>',
                        f'<span class="cover-badge" id="cover-badge">{esc(badge)}</span>', 1)
    html = html.replace('<td id="cover-versions"></td>',
                        f'<td id="cover-versions">{esc(type_def["version"])} · '
                        f'{esc(sr.TEMPLATE_VERSION)} · registry '
                        f'{esc(registry["registry_version"])}</td>', 1)
    html = html.replace('<td id="cover-generated"></td>',
                        f'<td id="cover-generated">{esc(generated_at)}</td>', 1)
    as_of = facts.get("as_of") or generated_at[:10]
    html = html.replace('<td id="cover-as-of"></td>',
                        f'<td id="cover-as-of">{esc(as_of)}</td>', 1)
    pin = str(facts.get("pin") or "").strip()
    if pin:
        html = html.replace('<td id="cover-pin"></td>',
                            f'<td id="cover-pin">{esc(pin)}</td>', 1)
    else:
        # A typed report need not sit under a thesis constitution; an em dash
        # in the reader-facing metadata block reads as missing data, so drop the
        # row instead (FR-010).
        html = html.replace(
            '<tr><th>Constitution</th><td id="cover-pin"></td></tr>', "", 1)
    cover_rd = esc(rd["cover"])
    if rd["explanation"]:
        cover_rd += f' <span class="rd-note">{esc(rd["explanation"])}</span>'
    html = html.replace('<td id="cover-readability"></td>',
                        f'<td id="cover-readability">{cover_rd}</td>', 1)
    html = html.replace('<div class="cover-universe" id="cover-universe"></div>',
                        f'<div class="cover-universe" id="cover-universe">{_universe_html(facts)}</div>', 1)
    html = html.replace("__SLUG__", esc(str(thesis.name).upper()), 1)
    html = html.replace("__TOTAL__", f"{total:02d}", 1)

    # Contents page: page 2 for reports of 8+ pages.
    if with_toc:
        entries = sr._toc_entries(pages_html)
        html = html.replace(TOC_PLACEHOLDER, _toc_page(
            entries, total, str(thesis.name).upper(),
            str(thesis.name).split("-", 1)[0], facts), 1)
    else:
        html = html.replace(TOC_PLACEHOLDER, "", 1)

    pages_html = sr._inject_page_chrome(pages_html, total, str(thesis.name).upper(),
                                        str(thesis.name).split("-", 1)[0])
    html = html.replace(sr.PAGES_COMMENT, pages_html, 1)
    facts2 = dict(facts)
    tail = "<!-- TAIL — the assembler appends one legal disclaimer page after the pages above. -->"
    if tail not in html:
        raise ValueError(f"template {sr.TEMPLATE} is missing the disclaimer TAIL marker")
    disclaimer = sr._disclaimer_section(total, thesis, facts2, generated_at,
                                        str(thesis.name).upper(),
                                        str(thesis.name).split("-", 1)[0])
    # FR-092(b): the assembler-owned "View pages / Sources" appendix sits
    # immediately BEFORE the disclaimer (the disclaimer stays the final page).
    appendix_html = ""
    if vp.find_urls(pages_html):
        appendix_section = vp.render_report_appendix(
            pages_html, vp.sources_for(thesis), page_no=total - 1)
        if appendix_section:
            appendix_html = sr._inject_page_chrome(
                appendix_section, total, str(thesis.name).upper(),
                str(thesis.name).split("-", 1)[0])
    html = html.replace(tail, appendix_html + disclaimer, 1)

    body_attrs = (f'<body data-sources-hash="{shash}" '
                  f'data-overflow-check="{overflow_method}" '
                  f'data-template-version="{sr.TEMPLATE_VERSION}" '
                  f'data-report-type="{esc(type_def["id"])}" '
                  f'data-report-type-version="{esc(type_def["version"])}" '
                  f'data-registry-version="{esc(registry["registry_version"])}" '
                  f'data-design-token-version="'
                  f'{esc(json.loads(DESIGN_TOKENS.read_text())["version"])}" '
                  f'data-body-hash="{body_hash(thesis)}" '
                  f'data-front-matter-hash="{front_matter_hash(thesis)}" '
                  f'data-citation-family-version="{vp.families_version()}">')
    if "<body>" not in html:
        raise ValueError("report template body tag changed; the assembler cannot "
                         "inject the source/body/front-matter pins")
    html = html.replace("<body>", body_attrs, 1)
    return html


# ── assemble ─────────────────────────────────────────────────────────────────

def _validate_manifest(manifest: dict) -> None:
    """The manifest is a contract artifact; validate it before it is written."""
    from jsonschema import Draft202012Validator
    schema = json.loads((ROOT / "contracts" / "report-manifest.schema.json")
                        .read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(manifest),
                    key=lambda e: list(e.path))
    if errors:
        raise ValueError("manifest does not conform to report-manifest.schema.json: "
                         + "; ".join(e.message for e in errors))


_AS_OF_KEYS = ("as_of", "event_date", "period_end", "filed_date",
               "publication_date", "date")


def _valid_date(value: object) -> str:
    """Return YYYY-MM-DD when the value starts with a real date, else ''."""
    m = re.match(r"^\s*(\d{4}-\d{2}-\d{2})", str(value or ""))
    if not m:
        return ""
    try:
        datetime.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        return ""
    return m.group(1)


def research_as_of(thesis: Path, facts: dict | None, front: dict | None,
                   default: str) -> str:
    """The research cutoff shown on the cover and pinned in the manifest.

    Precedence: an explicit front-matter `as_of`, the `_cross` synthesis date,
    then the newest dated artifact. A single-stock typed report has no
    `_cross` synthesis, which previously left the cover at `—` and the manifest
    at `1970-01-01`; the artifact dates answer the question honestly. With no
    dated source the publication date is the only defensible cutoff — never an
    epoch sentinel (FR-010).
    """
    # An author-set cutoff is a decision: it wins over every derived date.
    explicit = _valid_date((front or {}).get("as_of"))
    if explicit:
        return explicit
    candidates: list[str] = []
    d = _valid_date((facts or {}).get("as_of"))
    if d:
        candidates.append(d)
    for pattern in ("artifacts/**/*.md", "artifacts/**/*.json"):
        for path in sorted(thesis.glob(pattern)):
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            if path.suffix == ".json":
                try:
                    doc = json.loads(text)
                except ValueError:
                    continue
                fields = doc if isinstance(doc, dict) else {}
            else:
                fields = sr._frontmatter(text)
            for key in _AS_OF_KEYS:
                d = _valid_date(fields.get(key))
                if d:
                    candidates.append(d)
    return max(candidates) if candidates else _valid_date(default) or default


def _manifest(thesis: Path, type_def: dict, registry: dict, front: dict,
              shash: str, generated_at: str, logo_source: str,
              exhibit_count: int, method: str, total: int) -> dict:
    rd = sr._readability(thesis)
    iso = generated_at
    try:
        iso = datetime.strptime(generated_at, "%Y-%m-%d %H:%M UTC").strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        pass
    manifest = {
        "report_id": f"{thesis.name}::{type_def['id']}::report",
        "thesis_id": thesis.name,
        "format": "report",
        "report_type": {"id": type_def["id"], "version": type_def["version"]},
        "registry_version": registry["registry_version"],
        "template_version": sr.TEMPLATE_VERSION,
        "design_token_version": json.loads(DESIGN_TOKENS.read_text())["version"],
        "sources_hash": shash,
        "body_hash": body_hash(thesis),
        "front_matter_hash": front_matter_hash(thesis),
        "as_of": research_as_of(thesis, sr._header_facts(thesis), front, iso[:10]),
        "generated_at": iso,
        "logo_source": logo_source,
        "exhibit_count": exhibit_count,
        "readability": {"score": rd["score"], "previous": rd["previous"],
                        "explanation": rd["explanation"]},
        "overflow_check": {"method": method, "pages": total},
        "status": "delivered",
    }
    try:
        body_text = body_file(thesis).read_text(encoding="utf-8")
        manifest["view_page_citations"] = vp.manifest_block(
            body_text, vp.sources_for(thesis))
    except OSError:
        pass
    _validate_manifest(manifest)
    return manifest


def validate_v2(thesis: Path, artifact: str = "report") -> list[str]:
    thesis = Path(thesis).resolve()
    problems: list[str] = []
    if artifact in ("report", "both"):
        decl, type_def, registry = _load_declared(thesis)
        rt.check_surfaces(thesis, type_def)
        body_path = body_file(thesis)
        if not body_path.is_file():
            raise FrontMatterError(
                "report/body.html (or legacy report/content.html) not found — author "
                "the body before the front matter")
        body = body_path.read_text(encoding="utf-8")
        front = load_front_matter(thesis)
        if not front.get("body_hash"):
            problems.append("front matter has no body_hash — pin the final body "
                            "before authoring the summary (FR-020)")
        elif front.get("body_hash") != body_hash_from_text(body):
            raise StaleFrontMatterError(
                "report/front-matter.json is stale: report/body.html changed after "
                "the summary was pinned. Re-author the front matter (it is written "
                "last), then re-assemble. (exit 4)")
        problems += sr.gate_outline(thesis)
        problems += sr._validate_content(body, sr.pack_text(thesis))
        problems += gate_chapters(body, type_def)
        problems += gate_type_specific(body, type_def)
        problems += gate_outline_body_mapping(thesis, body)
        problems += gate_process_metadata(body)
        problems += gate_exhibits(body, type_def)
        problems += gate_exhibit_provenance(body, thesis)
        problems += sr._gate_page_shape(body)
        # The page-level Q95 gate predates chapters; a chapter opener is an
        # argument page whose pillars are <li>, not <p>. Run the old gate on the
        # non-opener pages so the two contracts do not contradict each other.
        # The marker sits on the heading element, not on <section>, so decide per
        # section body rather than by regex over the section start tag.
        non_openers = "".join(
            f"<section{attrs}>{section_body}</section>"
            for attrs, section_body in _sections(body)
            if "data-chapter-heading" not in section_body
            and not _attr(attrs, "data-placeholder"))
        problems += sr._gate_page_argument(non_openers)
        problems += sr._gate_charts(body)
        problems += sr._gate_self_consistency(body, sr._load_metrics(thesis))
        problems += sr.check_report_readability.check_interpretive_floor(body)
        problems += sr._readability(thesis)["problems"]
        # The front-matter anchors resolve against the renumbered body. Small
        # reports omit the contents page, so their body starts at page 2 — the
        # resolver must use the same start the assembler will.
        authored = len(re.findall(
            r'<section\b[^>]*class="[^"]*\bpage\b', body, re.I))
        start = 3 if authored >= 5 else 2
        numbered = _renumber_pages_start(_renumber_exhibits(body), start)
        problems += gate_front_matter(front, body, numbered, start)
    if artifact in ("deck", "both"):
        import check_deck
        problems += check_deck.validate(thesis)
    return problems


def _load_declared(thesis: Path):
    f = thesis / "report" / "report.json"
    if not f.is_file():
        raise ValueError("report/report.json not found — declare a report type")
    doc = json.loads(f.read_text(encoding="utf-8"))
    registry = rt.load_registry()
    type_def = rt.get_type(registry, str(doc.get("report_type") or ""))
    return doc, type_def, registry


def _renumber_pages_start(content: str, start: int) -> str:
    class _TagAttrs(_htmlparser.HTMLParser):
        def handle_starttag(self, tag, attrs):
            self.attrs = dict(attrs)

    toks = re.split(r"(<section\b[^>]*>)", content)
    out: list[str] = [toks[0]]
    n = 0
    for i in range(1, len(toks), 2):
        tag = toks[i]
        parser = _TagAttrs()
        parser.feed(tag)
        if "page" in (parser.attrs.get("class") or "").split():
            n += 1
            tag = re.sub(r'\s+data-report-page="[^"]*"', "", tag)
            tag = re.sub(r'\s+id="page-[^"]*"', "", tag)
            tag = tag[:-1] + f' data-report-page="{start + n - 1}" id="page-{start + n - 1}">'
        out.append(tag)
        if i + 1 < len(toks):
            out.append(toks[i + 1])
    return "".join(out)


def assemble_v2(thesis: Path, out_path: Path | None = None, *,
                check_only: bool = False) -> tuple[Path | None, str, bool]:
    thesis = Path(thesis).resolve()
    decl, type_def, registry = _load_declared(thesis)
    rt.check_surfaces(thesis, type_def)
    body_path = body_file(thesis)
    if not body_path.is_file():
        raise FrontMatterError("report/body.html not found")
    body = body_path.read_text(encoding="utf-8")
    front = load_front_matter(thesis)
    problems = validate_v2(thesis, "report")
    if problems:
        raise ValueError("report v2 validation failed:\n- " + "\n- ".join(problems))
    for advisory in sr._quality_advisories(body):
        print(f"advisory: {advisory}", file=sys.stderr)

    content = sr._auto_numeric_tables(
        _renumber_exhibits(sr.render_chart_tokens(body, thesis)))
    # A report of 8+ pages carries contents (FR-017). The authored body excludes
    # the cover, TOC and disclaimer; include the TOC for a substantial report.
    authored = len(re.findall(r'<section\b[^>]*class="[^"]*\bpage\b', body, re.I))
    page_budget = type_def.get("page_budget") or {}
    if page_budget and not (int(page_budget.get("min", 0)) <= authored
                            <= int(page_budget.get("max", 10**6))):
        print(f"advisory: body has {authored} pages; the {type_def.get('id')} "
              f"page budget is {page_budget.get('min')}–{page_budget.get('max')} "
              f"(body pages, excluding cover/contents/disclaimer)", file=sys.stderr)
    with_toc = authored >= 5
    start = 3 if with_toc else 2
    pages_html = _renumber_pages_start(content, start)
    # FR-092(b): the assembler injects the View pages / Sources appendix page
    # before the disclaimer when the body cites view-page links.
    appendix_pages = 1 if vp.find_urls(content) else 0
    total = authored + (3 if with_toc else 2) + appendix_pages
    shash = sr.sources_hash(thesis)
    facts = sr._header_facts(thesis)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    facts["as_of"] = research_as_of(thesis, facts, front, generated_at[:10])
    mode = "engine" if sr.check_page_overflow.engine_available() else "approximate"
    report_path = out_path or (thesis / "thesis-report.html")
    for tier in range(len(sr.check_page_overflow.FONT_TIERS)):
        html = build_html_v2(thesis, pages_html, front, facts, type_def, registry,
                             shash, generated_at, overflow_method=mode,
                             with_toc=with_toc, total=total)
        over, used = sr.check_page_overflow.check_with_mode(html, font_tier=tier)
        if used != mode:
            mode = used
            html = build_html_v2(thesis, pages_html, front, facts, type_def,
                                 registry, shash, generated_at, overflow_method=mode,
                                 with_toc=with_toc, total=total)
        if check_only:
            sr._print_heights(html, tier, over)
            if not over:
                return None, shash, False
            continue
        if not over:
            # The font-tier heuristic is the fallback; real layout is the gate.
            # Chrome measures fill, overflow and the cover rects; when Chrome is
            # absent the engine/approximate method already in `mode` stands.
            import measure_report
            try:
                measured = measure_report.measure_html(html, "report")
            except measure_report.MeasureError:
                measured = None
            if measured is not None:
                over = any(p.get("overflow") for p in measured.get("pages", []))
                if over:
                    continue  # try the next font tier
                if measured.get("problems"):
                    raise ValueError(
                        "report layout gate failed:\n- "
                        + "\n- ".join(measured["problems"]))
                if mode != "chrome-measured":
                    mode = "chrome-measured"
                    html = build_html_v2(thesis, pages_html, front, facts, type_def,
                                         registry, shash, generated_at,
                                         overflow_method=mode, with_toc=with_toc,
                                         total=total)
            # T039: the 058 blocking tier runs on the ASSEMBLED HTML so page 1's
            # lede and the contents page are inside the measurement, not only the
            # authored body.
            floor_problems = sr.check_report_readability.check_interpretive_floor(html)
            if floor_problems:
                raise ValueError("report readability floor failed on the assembled "
                                 "HTML:\n- " + "\n- ".join(floor_problems))
            # FR-092(b): the assembler-owned View pages / Sources appendix lists
            # exactly the distinct body links, grouped by class, immediately
            # before the disclaimer.
            vp_problems = vp.gate_view_pages(html, body, vp.sources_for(thesis))
            if vp_problems:
                raise ValueError("view-pages gate failed:\n- "
                                 + "\n- ".join(vp_problems))
            sr._write_generated(report_path, html)
            _logo_source = _logo(thesis, _primary_ticker(facts)[0])[1]
            exhibits = len(re.findall(
                r'<(?:figure|table)\b[^>]*\bdata-exhibit(?:\s|=|>)', pages_html,
                re.I))
            manifest = _manifest(thesis, type_def, registry, front, shash,
                                 generated_at, _logo_source, exhibits, mode, total)
            sr._write_generated(thesis / "report" / "manifest.json",
                                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
            return report_path, shash, False
    if not check_only:
        facts = sr._header_facts(thesis)
        md_path = report_path.with_suffix(".md")
        sr._write_generated(md_path, f"# {facts['name']} — Markdown Report "
                                     f"(HTML overflow gate unresolved)\n\n{sr.pack_text(thesis)}")
        html = build_html_v2(thesis, pages_html, front, facts, type_def, registry,
                             shash, generated_at, overflow_method=mode,
                             with_toc=with_toc, total=total)
        sr._write_generated(report_path, html)
    return report_path, shash, True
