#!/usr/bin/env python3
"""view_pages.py — view-page citations across every registered class
(spec 072 A8 / S8, FR-090–FR-095).

One contract, owned by spec 041 (FR-055 / FR-063; `contracts/citation-url.md`,
`contracts/medical-viewer.md`): every citation hyperlink is a full
`https://agentii.ai/v/{owner}/{citation_id}/{page?}` URL whose owner is the
polymorphic subject key (a bare ticker, `CHEMBL…`, `NDA…`, a device submission,
`ing:UNII-…`, `universe`, an AdCom meeting slug, a reserved word) and whose
citation-id class comes from the family table — **registry-driven; 072 keeps no
allow-list of its own**.

This module is the offline half:

  - `contracts/citation-families.json` — a versioned offline copy of the owner
    family table + citation-id classes (the gate never calls the platform,
    FR-062);
  - `build_sources()` / `report/sources.json` — the pack's used-surface list and
    the verbatim view-page URLs (FR-093);
  - `gate_antifabrication()` — every link is pack-backed AND resolves in the
    family table (FR-094);
  - `gate_coverage()` — a used surface with a view-page class has ≥1 link of
    that class, report-level per class (FR-093);
  - `render_report_appendix()` / `render_deck_appendix()` — the assembler-owned
    View pages / Sources appendix (FR-092(b) / FR-095);
  - `gate_view_pages()` — the appendix lists exactly the distinct body links,
    grouped by class, immediately before the disclaimer (FR-092(b)).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAMILIES_PATH = ROOT / "contracts" / "citation-families.json"
SOURCES_REL = Path("report") / "sources.json"

# A full view-page URL: https://agentii.ai/v/{owner}/{citation_id}[/{page}]
_VIEW_URL_RE = re.compile(
    r"https://agentii\.ai/v/([^/\s\"'<>]+)/([^/\s\"'<>]+)(?:/([^/\s\"'<>]+))?")
_ANY_VIEW_URL_RE = re.compile(r"https://agentii\.ai/v/[^\s\"'<>]+")
_SHORT_FORM_RE = re.compile(r"https?://agentii\.ai/view\?[^\s\"'<>]*")

# The appendix page/slide is assembler-owned: the reserved class + data marker.
APPENDIX_CLASS = "view-pages"
APPENDIX_ATTR = "data-view-pages"


# ─────────────────────────── family table + resolution ───────────────────────

def load_families(path: Path | str | None = None) -> dict:
    p = Path(path) if path else FAMILIES_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def families_version(families: dict | None = None) -> str:
    return str((families or load_families()).get("version") or "")


def _as_families(families) -> dict:
    if isinstance(families, dict) and "owner_families" in families:
        return families
    if isinstance(families, dict):
        return load_families(families.get("path"))
    return load_families()


def parse_view_url(url: str):
    """`(owner, citation_id, page)` for a full view-page URL, else None.

    Only the occupied three-segment shape is accepted; the legacy `/view?t=…`
    short form is NOT a view-page URL (callers reject it separately)."""
    m = _VIEW_URL_RE.fullmatch((url or "").strip())
    if not m:
        return None
    return m.group(1), m.group(2), m.group(3)


def resolve_owner_family(owner: str, families: dict | None = None):
    """`(family_record, matched_owner)` or `(None, None)`.

    Dispatch order is the registry's: reserved words (priority 10) → structured
    families (20) → ticker LAST (99). A lowercase spelling resolves through its
    uppercase form, as the platform API uppercases the first URL segment.
    """
    fams = _as_families(families)
    ordered = sorted(fams.get("owner_families") or [],
                     key=lambda f: (int(f.get("priority", 99)), f.get("owner_type", "")))
    for cand in (owner, owner.upper()):
        for fam in ordered:
            if re.fullmatch(fam["pattern"], cand, flags=re.ASCII):
                return fam, cand
    return None, None


def class_of(citation_id: str, families: dict | None = None) -> str | None:
    fams = _as_families(families)
    for entry in fams.get("citation_classes") or []:
        if re.fullmatch(entry["pattern"], citation_id or "", flags=re.ASCII):
            return entry["class"]
    return None


def class_label(klass: str, families: dict | None = None) -> str:
    fams = _as_families(families)
    for entry in fams.get("citation_classes") or []:
        if entry["class"] == klass:
            return str(entry.get("label") or klass)
    return klass


def resolve(url: str, families: dict | None = None) -> dict | None:
    """Resolve a full view-page URL to its class record, or None.

    None means the owner family or the citation-id class is not declared by the
    family table (FR-091: it MUST fail the citation gate, never be rewritten)."""
    fams = _as_families(families)
    parsed = parse_view_url(url)
    if not parsed:
        return None
    owner, cid, page = parsed
    fam, matched = resolve_owner_family(owner, fams)
    if not fam:
        return None
    klass = class_of(cid, fams)
    if not klass:
        return None
    return {
        "url": url.strip(),
        "owner": matched,
        "owner_family": fam["owner_type"],
        "citation_id": cid,
        "class": klass,
        "page": page,
        "source_surface": (fams.get("surface_by_class") or {}).get(klass),
    }


def citation_label(entry: dict) -> str:
    """The visible label for a view-page citation (never a fabricated ticker)."""
    owner = str(entry.get("owner") or "")
    cid = str(entry.get("citation_id") or "")
    klass = entry.get("class")
    page = str(entry.get("page") or "")
    page_num = page[4:] if page.startswith("page") else page
    if klass == "drug_knowledge_card":
        base = f"drug card {owner}"
    elif klass == "universe_snapshot":
        base = f"universe {cid}"
    else:
        base = cid
    return f"{base} p{page_num}" if page_num else base


# ──────────────────────────── URL discovery ─────────────────────────────────

def find_urls(text: str) -> list[str]:
    """Distinct full view-page URLs in `text`, in order of appearance."""
    seen: list[str] = []
    for m in _ANY_VIEW_URL_RE.finditer(text or ""):
        url = m.group(0).rstrip(".,;:)]}")
        if url not in seen:
            seen.append(url)
    return seen


def find_short_forms(text: str) -> list[str]:
    return sorted(set(_SHORT_FORM_RE.findall(text or "")))


# ──────────────────────────── pack: report/sources.json ─────────────────────

def _surface_order(families: dict) -> list[str]:
    return [c["class"] for c in families.get("citation_classes") or []]


def build_sources_from_pack(pack_txt: str, families: dict | None = None) -> dict:
    """The deterministic `report/sources.json` document (data-model §18.2).

    `view_pages[]` — every view-page URL present in the pack, with the verbatim
    URL and its resolved class. `used_surfaces[]` — the evidence data surfaces
    the pack used, derived from the URLs found in the retrieval artifacts, each
    with its view-page class where one exists (a surface with no view page
    carries `view_page_class: null`).
    """
    fams = _as_families(families)
    by_url: dict[str, dict] = {}
    artifacts_for: dict[str, list[str]] = {}
    surface_artifacts: dict[str, set[str]] = {}
    current = None
    for line in (pack_txt or "").splitlines():
        if line.startswith("## Source — "):
            current = line[len("## Source — "):].strip()
        elif line.startswith("## Artifact — "):
            current = line[len("## Artifact — "):].strip()
        for url in find_urls(line):
            info = resolve(url, fams)
            if info is None:
                info = {"url": url, "owner": None, "owner_family": None,
                        "citation_id": None, "class": None, "page": None,
                        "source_surface": None}
            if url not in by_url:
                rec = dict(info)
                rec["label"] = citation_label(info) if info.get("class") else url
                by_url[url] = rec
                artifacts_for[url] = []
            if current and current not in artifacts_for[url]:
                artifacts_for[url].append(current)
            if info.get("class") and current:
                surface_artifacts.setdefault(info["class"], set()).add(current)
    view_pages = [by_url[u] for u in sorted(by_url)]
    used_surfaces: list[dict] = []
    for klass in _surface_order(fams):
        if klass in surface_artifacts:
            used_surfaces.append({
                "surface": (fams.get("surface_by_class") or {}).get(klass, klass),
                "view_page_class": klass,
                "evidence_artifacts": sorted(surface_artifacts[klass]),
            })
    # A surface with no view page carries a null class (data-model §18.2).
    used_surfaces.append({"surface": "metrics", "view_page_class": None,
                          "evidence_artifacts": ["report/metrics.json"]})
    return {
        "citation_family_version": families_version(fams),
        "used_surfaces": used_surfaces,
        "view_pages": view_pages,
    }


def build_sources(thesis: Path, pack_txt: str | None = None) -> dict:
    """Build `sources` for a thesis from its pack text (lazy import: the pack
    text builder lives in synthesize_report, which imports this module)."""
    if pack_txt is None:
        import synthesize_report as sr
        pack_txt = sr.pack_text(thesis)
    return build_sources_from_pack(pack_txt)


def load_sources(thesis: Path) -> dict | None:
    path = Path(thesis) / SOURCES_REL
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def sources_for(thesis: Path, pack_txt: str | None = None) -> dict:
    """The pack's `report/sources.json` when it exists, else a fresh build."""
    return load_sources(thesis) or build_sources(thesis, pack_txt)


def write_sources(thesis: Path, sources: dict) -> Path:
    path = Path(thesis) / SOURCES_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sources, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


# ──────────────────────────── gates ──────────────────────────────────────────

def gate_antifabrication(content: str, sources: dict,
                         families: dict | None = None) -> list[str]:
    """`citation-antifabrication` (FR-090, FR-091, FR-094).

    Every `agentii.ai/v/…` href in the body must be an exact member of the
    pack's `view_pages[]` AND resolve against the family table (owner family +
    citation-id class). The legacy `/view?t=…` short form is rejected."""
    fams = _as_families(families)
    pack_urls = {str(v.get("url")) for v in (sources or {}).get("view_pages", [])}
    problems: list[str] = []
    for short in find_short_forms(content):
        problems.append(
            f"citation link '{short}' is the legacy `/view?t=` short form; emit the full "
            f"agentii.ai/v/{{owner}}/{{citation_id}}/{{page}} URL (FR-090)")
    for url in find_urls(content):
        info = resolve(url, fams)
        if info is None:
            problems.append(
                f"citation href '{url}' does not resolve in the citation family "
                f"table — unregistered owner family or citation class (FR-091)")
        elif url not in pack_urls:
            problems.append(
                f"citation href '{url}' is not backed by any source file "
                f"(fabricated citation_id)")
    return problems


def gate_coverage(content: str, sources: dict,
                  families: dict | None = None,
                  *, exhibit_source_attr: bool = True) -> list[str]:
    """`citation-coverage` (FR-092(a) inline sources, FR-093).

    For each `used_surfaces[]` entry with a non-null view-page class, the body
    must carry at least one pack-backed link of that class (report-level per
    class; an unused surface creates no requirement). When the report cites
    view-page links at all, every exhibit source line must carry one for its
    data surface (FR-092(a); the report's exhibits carry `data-exhibit-source`;
    the deck's exhibit rule is `deck-citations`)."""
    fams = _as_families(families)
    pack_urls = {str(v.get("url")) for v in (sources or {}).get("view_pages", [])}
    linked_classes: set[str] = set()
    for url in find_urls(content):
        if url not in pack_urls:
            continue
        info = resolve(url, fams)
        if info:
            linked_classes.add(info["class"])
    problems: list[str] = []
    for surface in (sources or {}).get("used_surfaces", []):
        klass = surface.get("view_page_class")
        if not klass:
            continue
        if klass not in linked_classes:
            problems.append(
                f"citation-coverage: the report used the {surface.get('surface')} "
                f"surface but cites no {klass} view-page link (FR-093)")
    if linked_classes and exhibit_source_attr:
        for i, m in enumerate(re.finditer(
                r'<(?:figure|table)\b[^>]*\bdata-exhibit(?:\s|=|>)[^>]*>',
                content, re.I), 1):
            attrs = m.group(0)
            src = re.search(r'data-exhibit-source="([^"]*)"', attrs, re.I)
            if not src or not find_urls(src.group(1)):
                problems.append(
                    f"exhibit {i} source line carries no view-page link for its "
                    f"data surface (FR-092(a))")
    return problems


def _appendix_entries(pages_html: str, sources: dict,
                      families: dict | None = None) -> list[tuple[str, dict]]:
    """Distinct body view-page URLs → (class, {url, label}) in class order."""
    fams = _as_families(families)
    by_url = {str(v.get("url")): v for v in (sources or {}).get("view_pages", [])}
    entries: list[tuple[str, dict]] = []
    for url in find_urls(pages_html):
        info = resolve(url, fams) or {}
        klass = info.get("class") or "document"
        rec = by_url.get(url) or {}
        label = rec.get("label") or citation_label(info) if info else url
        entries.append((klass, {"url": url, "label": label}))
    order = {k: i for i, k in enumerate(_surface_order(fams))}
    entries.sort(key=lambda e: (order.get(e[0], len(order)), e[1]["url"]))
    return entries


def _appendix_groups(entries) -> list[tuple[str, list[dict]]]:
    groups: list[tuple[str, list[dict]]] = []
    for klass, rec in entries:
        if not groups or groups[-1][0] != klass:
            groups.append((klass, []))
        groups[-1][1].append(rec)
    return groups


def _appendix_body(pages_html: str, sources: dict, families: dict | None) -> str:
    fams = _as_families(families)
    groups = _appendix_groups(_appendix_entries(pages_html, sources, fams))
    if not groups:
        return ""
    parts = ['<div class="view-pages-body">']
    for klass, items in groups:
        parts.append(f'<div class="view-pages-group" data-class="{klass}">')
        parts.append(f'<h3 class="view-pages-class">{class_label(klass, fams)}</h3>')
        parts.append('<ul class="view-pages-list">')
        for it in items:
            parts.append(
                f'<li><a href="{it["url"]}">{it["label"]}</a></li>')
        parts.append("</ul></div>")
    parts.append("</div>")
    return "".join(parts)


def render_report_appendix(pages_html: str, sources: dict, *, page_no: int,
                           families: dict | None = None) -> str:
    """The assembler-owned View pages / Sources tail page (FR-092(b)).

    Returns the `<section class="page view-pages" ...>` (caller applies the page
    chrome); empty string when the body cites no view-page link."""
    body = _appendix_body(pages_html, sources, families)
    if not body:
        return ""
    return (f'<section class="page {APPENDIX_CLASS}" '
            f'data-report-page="{page_no}" {APPENDIX_ATTR}="{APPENDIX_CLASS}">'
            f'<h2 class="view-pages-title">View pages / Sources</h2>'
            f'<p class="view-pages-intro">Every citation in this report opens its '
            f'agentii.ai view page. Links are grouped by citation class.</p>'
            f'{body}</section>')


def render_deck_appendix(body_html: str, sources: dict, *, slide_no: int,
                         families: dict | None = None) -> str:
    """The assembler-owned deck sources appendix slide (FR-095)."""
    body = _appendix_body(body_html, sources, families)
    if not body:
        return ""
    return (f'<section class="slide appendix {APPENDIX_CLASS}" '
            f'data-slide="{slide_no}" data-kind="appendix" '
            f'{APPENDIX_ATTR}="{APPENDIX_CLASS}">'
            f'<header class="slide-head"><span class="deck-title">View pages'
            f'</span><span class="section-indicator">Sources</span>'
            f'<span class="slide-number">{slide_no:02d}</span></header>'
            f'<h2 class="slide-title">View pages / Sources</h2>'
            f'{body}</section>')


def gate_view_pages(assembled_html: str, body_html: str, sources: dict,
                    families: dict | None = None) -> list[str]:
    """`view-pages` (FR-092(b)): the appendix lists exactly the distinct body
    links, grouped by class, immediately before the disclaimer."""
    problems: list[str] = []
    body_urls = find_urls(body_html)
    m = re.search(
        r'<section\b[^>]*class="[^"]*\b' + re.escape(APPENDIX_CLASS) +
        r'\b[^"]*"[^>]*>.*?</section>', assembled_html, re.S)
    if not body_urls:
        if m:
            problems.append(
                "the View pages / Sources appendix exists but the body cites no "
                "view-page link (FR-092(b))")
        return problems
    if not m:
        return ["the assembled report has no View pages / Sources appendix "
                "(FR-092(b))"]
    appendix_urls = find_urls(m.group(0))
    missing = [u for u in body_urls if u not in appendix_urls]
    extra = [u for u in appendix_urls if u not in body_urls]
    for u in missing:
        problems.append(
            f"the View pages / Sources appendix is missing body link '{u}' "
            f"(FR-092(b))")
    for u in extra:
        problems.append(
            f"the View pages / Sources appendix lists '{u}', which is absent from "
            f"the body (hand-authored entry, FR-092(b))")
    for klass in sorted({(resolve(u, families) or {}).get("class") or "document"
                         for u in body_urls}):
        if f'data-class="{klass}"' not in m.group(0):
            problems.append(
                f"the View pages / Sources appendix carries no '{klass}' group "
                f"(FR-092(b))")
    # Immediately before the disclaimer: no page section may sit between them.
    sections = list(re.finditer(r'<section\b[^>]*class="([^"]*)"', assembled_html))
    appendix_idx = next((i for i, s in enumerate(sections)
                         if APPENDIX_CLASS in s.group(1).split()), None)
    disclaimer_idx = next((i for i, s in enumerate(sections)
                           if "disclaimer" in s.group(1).split()), None)
    if appendix_idx is not None and disclaimer_idx is not None and \
            disclaimer_idx != appendix_idx + 1:
        problems.append(
            "the View pages / Sources appendix is not immediately before the "
            "disclaimer page (FR-092(b))")
    return problems


def manifest_block(body_html: str, sources: dict,
                   families: dict | None = None) -> dict:
    """`view_page_citations` for the report/deck manifest (view-page-citations §7)."""
    fams = _as_families(families)
    classes: list[str] = []
    for url in find_urls(body_html):
        info = resolve(url, fams)
        if info and info["class"] not in classes:
            classes.append(info["class"])
    return {
        "count": len(find_urls(body_html)),
        "classes": classes,
        "family_table_version": families_version(fams),
    }
