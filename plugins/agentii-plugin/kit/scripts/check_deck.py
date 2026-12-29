#!/usr/bin/env python3
"""check_deck.py — the landscape deck loader, gates and assembler (spec 072 US7).

The deck is the same research presented at 16:9: one message per slide, an
action title that states the conclusion, one exhibit with a source, section
dividers that state their section's conclusion, a persistent navigation band and
speaker notes kept out of the printed PDF.

Artifacts (all under `<thesis>/deck/`):
  slide-plan.yaml     the MECE plan: every slide's message, kind and section;
                      authored and finalised BEFORE any slide (FR-084)
  front-matter.json   cover subtitle, governing thought, 3–4 pillars, section
                      conclusions; body_hash pinned; authored LAST (FR-079)
  body.html           authored slides 2..N-1; the cover and disclaimer are
                      template-owned and injected at assembly
  speaker-notes.md    one `## Slide N — title` entry per content slide (FR-080)

The assembled deliverable is `<thesis>/deck-report.html`; `render_report.py`
prints it at 720 × 405 pt. Gate ids are listed in contracts/deck-html.md §8.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))

import synthesize_report as sr  # noqa: E402
import report_v2 as rv  # noqa: E402
import view_pages as vp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "contracts" / "slide-plan.schema.json"
TEMPLATE = (ROOT / "plugins" / "vertical-plugins" / "scenarios" / "templates"
            / "deck-report.html")
TOKENS = TEMPLATE.parent / "design-tokens.json"


def _template_version() -> str:
    """`1.0.0+<hash>` — the deck template version moves when the file does."""
    return "1.0.0+" + hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()[:7]


TEMPLATE_VERSION = _template_version()

_LABELS = {
    "market overview", "summary", "agenda", "appendix", "introduction",
    "overview", "takeaways", "conclusion", "contents", "outlook",
    "background", "key points", "situation", "analysis",
}
_STOP = set("a an the and or of to in on for at by with from is are was were be "
            "as that this it its into than then so we our their".split())


class DeckError(ValueError):
    pass


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9$%.]+", text))


def _norm(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP}


def body_hash(thesis: Path) -> str:
    p = thesis / "deck" / "body.html"
    return hashlib.sha256(p.read_bytes()).hexdigest()


def plan_hash(thesis: Path) -> str:
    p = thesis / "deck" / "slide-plan.yaml"
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_plan(thesis: Path) -> dict:
    p = thesis / "deck" / "slide-plan.yaml"
    if not p.is_file():
        raise DeckError(
            "deck/slide-plan.yaml not found — author the slide plan before any "
            "slide. It gives every slide one message and maps each message to a "
            "section and an exhibit (FR-084).")
    try:
        plan = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise DeckError(f"{p}: not valid YAML: {exc}") from exc
    errors = sorted(Draft202012Validator(json.loads(SCHEMA.read_text())).iter_errors(plan),
                    key=lambda e: list(e.path))
    if errors:
        raise DeckError(f"{p}: slide plan invalid: "
                        + "; ".join(e.message for e in errors))
    return plan


def load_front_matter(thesis: Path) -> dict:
    p = thesis / "deck" / "front-matter.json"
    if not p.is_file():
        raise DeckError(
            "deck/front-matter.json not found — author it after the body slides "
            "are final; it carries the cover subtitle, governing thought and "
            "section conclusions with the body hash pinned (FR-079).")
    try:
        front = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise DeckError(f"{p}: not valid JSON: {exc}") from exc
    if not isinstance(front, dict):
        raise DeckError(f"{p}: must be a JSON object")
    return front


def _sections(content: str) -> list[tuple[dict, str]]:
    out = []
    for m in re.finditer(r"<section\b([^>]*)>(.*?)</section>", content, re.S | re.I):
        attrs = dict(re.findall(r'([a-zA-Z0-9_-]+)\s*=\s*"([^"]*)"', m.group(1)))
        out.append((attrs, m.group(2)))
    return out


def gate_plan(plan: dict, type_def: dict) -> list[str]:
    problems: list[str] = []
    slides = plan.get("slides") or []
    numbers = [s.get("number") for s in slides]
    if numbers != list(range(1, len(slides) + 1)):
        problems.append(f"slide numbers must be contiguous 1..{len(slides)}, got "
                        f"{numbers}")
    if slides and slides[0].get("kind") != "cover":
        problems.append("slide 1 must be the cover")
    if len(slides) > 1 and slides[1].get("kind") != "executive_summary":
        problems.append("slide 2 must be the executive summary")
    if slides and slides[-1].get("kind") != "disclaimer":
        problems.append("the final slide must be the disclaimer")
    ids = [s.get("id") for s in plan.get("sections") or []]
    if len(ids) != len(set(ids)):
        problems.append("section ids are not unique")
    conclusions = [(s.get("id"), _norm(str(s.get("conclusion") or "")))
                   for s in plan.get("sections") or []]
    for i in range(len(conclusions)):
        for j in range(i + 1, len(conclusions)):
            a, b = conclusions[i][1], conclusions[j][1]
            if a and b and len(a & b) / len(a | b) >= 0.8:
                problems.append(f"sections '{conclusions[i][0]}' and "
                                f"'{conclusions[j][0]}' assert the same conclusion "
                                f"(FR-074 MECE)")
    by_id = {s["id"]: s for s in plan.get("sections") or []}
    divs = [s for s in slides if s.get("kind") == "divider"]
    if len(divs) != len(by_id):
        problems.append(f"{len(by_id)} section(s) but {len(divs)} divider(s); every "
                        f"section carries exactly one conclusion divider (FR-074)")
    if [d.get("section") for d in divs] != ids:
        problems.append("dividers must follow the section order declared in plan.sections")
    for s in slides:
        if s.get("kind") in ("content", "divider") and s.get("section") not in by_id:
            problems.append(f"slide {s.get('number')}: section {s.get('section')!r} "
                            f"does not resolve")
    with_content = {s.get("section") for s in slides if s.get("kind") == "content"}
    for sid in ids:
        if sid not in with_content:
            problems.append(f"section '{sid}' has a divider but no content slide — "
                            f"the executive summary would trace to nothing "
                            f"(deck-traceability)")
    # deck-grammar: content follows its own divider; appendix comes after all
    # content; nothing follows the disclaimer (checked above).
    current = None
    seen_appendix = False
    body_slides = slides[2:-1]
    for idx, s in enumerate(body_slides):
        kind = s.get("kind")
        if kind == "divider":
            current = s.get("section")
        elif kind == "content":
            if seen_appendix:
                problems.append(f"slide {s.get('number')}: content follows the "
                                f"appendix — the appendix is last before the "
                                f"disclaimer (deck-grammar)")
            if s.get("section") != current:
                problems.append(f"slide {s.get('number')}: content slide for "
                                f"{s.get('section')!r} does not follow its own "
                                f"divider (current section {current!r}) "
                                f"(deck-grammar)")
        elif kind == "appendix":
            seen_appendix = True
            if idx != len(body_slides) - 1:
                problems.append(f"slide {s.get('number')}: the appendix must be the "
                                f"last slide before the disclaimer (deck-grammar)")
    msgs = [(s.get("number"), _norm(str(s.get("message") or ""))) for s in slides]
    for i in range(len(msgs)):
        for j in range(i + 1, len(msgs)):
            a, b = msgs[i][1], msgs[j][1]
            if a and b and len(a & b) / len(a | b) >= 0.9:
                problems.append(f"slides {msgs[i][0]} and {msgs[j][0]} assert the "
                                f"same message (structural duplicate)")
    budget = (type_def.get("deck_variant") or {}).get("slide_budget") or {}
    total = len(slides)
    if budget and not (int(budget.get("min", 0)) <= total <= int(budget.get("max", 10**6))):
        problems.append(f"deck has {total} slides; the {type_def.get('id')} budget is "
                        f"{budget.get('min')}–{budget.get('max')} including the cover "
                        f"and disclaimer (FR-078)")
    return problems


def gate_front_matter(front: dict, plan: dict, thesis: Path) -> list[str]:
    problems: list[str] = []
    if front.get("body_hash") != body_hash(thesis):
        problems.append("deck front matter is stale: body_hash does not match "
                        "deck/body.html — re-author deck/front-matter.json")
    cover = front.get("cover") or {}
    if not str(cover.get("subtitle") or "").strip():
        problems.append("deck cover has no one-line subtitle (FR-085)")
    elif _words(cover["subtitle"]) > 30:
        problems.append("deck cover subtitle exceeds 30 words")
    if not str(cover.get("compliance") or "").strip():
        problems.append("deck cover has no one-line compliance notice (FR-086)")
    thought = str(front.get("governing_thought") or "")
    if not thought:
        problems.append("deck front matter has no governing thought (FR-074)")
    elif _words(thought) > 30:
        problems.append("governing thought exceeds 30 words")
    pillars = front.get("pillars")
    if not isinstance(pillars, list) or not 3 <= len(pillars) <= 4:
        problems.append(f"the executive summary needs 3–4 pillars (got "
                        f"{len(pillars) if isinstance(pillars, list) else 'none'}) "
                        f"(FR-074)")
        pillars = pillars if isinstance(pillars, list) else []
    section_ids = {s["id"] for s in plan.get("sections") or []}
    traced = {p.get("section") for p in pillars if isinstance(p, dict)}
    for p in pillars:
        if not isinstance(p, dict):
            problems.append("a pillar must be an object with text + section")
            continue
        if not str(p.get("text") or "").strip():
            problems.append("a pillar has no text")
        if p.get("section") not in section_ids:
            problems.append(f"pillar section {p.get('section')!r} does not "
                            f"resolve to a planned section")
    missing = sorted(section_ids - traced)
    if missing:
        problems.append(f"executive summary does not trace to section(s): {missing} "
                        f"(FR-074)")
    conclusions = front.get("sections") or {}
    for sec in plan.get("sections") or []:
        if str(conclusions.get(sec["id"]) or "").strip() != str(sec["conclusion"]).strip():
            problems.append(f"section '{sec['id']}' conclusion in deck/front-matter.json "
                            f"does not match the slide plan")
    return problems


def gate_body(body: str, plan: dict, front: dict) -> list[str]:
    problems: list[str] = []
    slides = plan.get("slides") or []
    plan_by_n = {s["number"]: s for s in slides}
    body_slides = _sections(body)
    if not body_slides:
        return ["deck/body.html carries no <section class=\"slide\">"]
    seen: list[int] = []
    for attrs, inner in body_slides:
        cls = (attrs.get("class") or "").split()
        if "slide" not in cls:
            problems.append("a section in deck/body.html is not a slide")
            continue
        n_raw = attrs.get("data-slide")
        if not n_raw or not n_raw.isdigit():
            problems.append("a slide has no numeric data-slide")
            continue
        n = int(n_raw)
        seen.append(n)
        planned = plan_by_n.get(n)
        if not planned:
            problems.append(f"slide {n} is not in the slide plan")
            continue
        if n in (1, len(slides)):
            problems.append(f"slide {n} is template-owned (cover/disclaimer); the "
                            f"author writes from slide 2 to {len(slides) - 1}")
            continue
        kind = planned["kind"]
        if kind not in cls:
            problems.append(f"slide {n}: plan says {kind!r} but the element's class "
                            f"is {cls}")
        if kind in ("content", "divider"):
            if attrs.get("data-section") != planned.get("section"):
                problems.append(f"slide {n}: data-section {attrs.get('data-section')!r} "
                                f"does not match the plan's "
                                f"{planned.get('section')!r}")
        head = re.search(r'<header\b[^>]*class="[^"]*slide-head[^"]*"[^>]*>(.*?)</header>',
                         inner, re.S | re.I)
        if not head:
            problems.append(f"slide {n} has no navigation band (.slide-head) (FR-076)")
        else:
            band = _text(head.group(1))
            if str(n) not in band and f"{n:02d}" not in band:
                problems.append(f"slide {n}: navigation band does not carry the slide "
                                f"number")
            if not re.search(r"section-indicator|deck-title", head.group(1), re.I):
                problems.append(f"slide {n}: navigation band carries no deck "
                                f"title/section indicator")
            deck_title = str((front.get("cover") or {}).get("title") or "")
            if deck_title:
                wanted = _norm(deck_title)
                if wanted and len(wanted & _norm(band)) / len(wanted) < 0.5:
                    problems.append(f"slide {n}: navigation band does not name the "
                                    f"deck title {deck_title!r} (FR-076)")
            if planned.get("section"):
                section_words = _norm(str(planned["section"]).replace("_", " "))
                if section_words and \
                        len(section_words & _norm(band)) / len(section_words) < 0.5:
                    problems.append(f"slide {n}: navigation band does not name the "
                                    f"current section {planned['section']!r} "
                                    f"(FR-076)")
        foot = re.search(r'<footer\b[^>]*class="[^"]*slide-foot[^"]*"[^>]*>'
                         r'(.*?)</footer>', inner, re.S | re.I)
        if not foot or not re.search(rf"\b{n}\s+of\s+\d+", _text(foot.group(1))):
            problems.append(f"slide {n} has no 'N of M' slide-number footer (FR-076)")
        if kind == "content":
            problems += _gate_content_slide(n, inner, planned.get("exhibit_ref"))
        elif kind == "divider":
            problems += _gate_divider(n, inner, planned, front)
        elif kind == "executive_summary":
            problems += _gate_exec_summary(n, inner, front)
        elif kind == "appendix":
            if not re.search(r"<h2\b", inner, re.I):
                problems.append(f"appendix slide {n} has no heading")
    expected = list(range(2, len(slides)))
    if seen != expected:
        problems.append(f"authored slides must appear in order {expected}, got {seen}")
    return problems


def _gate_content_slide(n: int, inner: str, exhibit_ref: str | None = None) -> list[str]:
    problems: list[str] = []
    title_m = re.search(r'<h2\b[^>]*class="[^"]*slide-title[^"]*"[^>]*>(.*?)</h2>',
                        inner, re.S | re.I)
    if not title_m:
        problems.append(f"content slide {n} has no action title (FR-072)")
    else:
        title = _text(title_m.group(1))
        if _words(title) > 20:
            problems.append(f"slide {n} title is {_words(title)} words; the limit is "
                            f"20 (FR-072)")
        if title.lower().strip(" .:") in _LABELS or title.isupper():
            problems.append(f"slide {n} title is a label, not a conclusion: {title!r} "
                            f"(FR-072)")
        if len(_norm(title)) < 3:
            problems.append(f"slide {n} title is too short to assert anything: "
                            f"{title!r}")
        if re.search(r"[.!?]\s+[A-Z]", title):
            problems.append(f"slide {n} title carries more than one sentence; the "
                            f"action title is exactly one (FR-072)")
    figures = re.findall(r'<figure\b[^>]*class="[^"]*slide-exhibit[^"]*"[^>]*>.*?</figure>',
                         inner, re.S | re.I)
    if len(figures) != 1:
        problems.append(f"content slide {n} carries {len(figures)} exhibits; exactly "
                        f"one is required (FR-073)")
    else:
        fig = figures[0]
        cap = re.search(r"<figcaption\b[^>]*>(.*?)</figcaption>", fig, re.S | re.I)
        if not cap:
            problems.append(f"slide {n} exhibit has no source line (FR-076)")
        else:
            cap_text = _text(cap.group(1))
            if not re.search(r"source\s*:", cap_text, re.I) and \
                    not re.search(r"agentii\.ai/v/", cap_text, re.I):
                problems.append(f"slide {n} exhibit caption carries no source line "
                                f"(FR-076)")
        if not re.search(r"<(table|img|svg|canvas)\b|\bdata-chart\s*=", fig, re.I):
            problems.append(f"slide {n} exhibit carries no chart, table or diagram")
        kind_m = re.search(r'data-chart="([^"]+)"', fig, re.I)
        spec_m = re.search(r"data-spec='([^']*)'", fig, re.I)
        height_m = re.search(r'data-height="(\d+)"', fig, re.I)
        if kind_m and not spec_m:
            problems.append(f"slide {n} chart token has no data-spec")
        if kind_m and (not height_m or int(height_m.group(1)) <= 0):
            problems.append(f"slide {n} chart token has no positive data-height")
        if kind_m and spec_m:
            try:
                spec = json.loads(_html.unescape(spec_m.group(1)))
            except ValueError:
                problems.append(f"slide {n} chart token carries invalid JSON")
            else:
                kind = kind_m.group(1)
                required = getattr(sr, "_CHART_REQUIRED", {}).get(kind)
                if required is None:
                    problems.append(f"slide {n} chart token has unknown kind {kind!r}")
                else:
                    for key in required:
                        if key not in spec:
                            problems.append(
                                f"slide {n} chart {kind}: data-spec missing {key!r}")
                    try:
                        sr.chart_render._check_points(kind, spec)
                    except ValueError as exc:
                        problems.append(f"slide {n} chart token is degenerate: {exc}")
        if exhibit_ref:
            m_ref = re.search(r'data-exhibit-ref="([^"]+)"', fig, re.I)
            if not m_ref:
                problems.append(f"slide {n} exhibit carries no data-exhibit-ref; the "
                                f"plan maps this slide to {exhibit_ref!r} "
                                f"(deck-traceability)")
            elif m_ref.group(1).strip() != str(exhibit_ref).strip():
                problems.append(f"slide {n} exhibit_ref {m_ref.group(1)!r} does not "
                                f"match the plan's {exhibit_ref!r} "
                                f"(deck-traceability)")
    title_pos = inner.find("slide-title")
    take_pos = inner.find("slide-takeaway")
    fig_pos = inner.find("slide-exhibit")
    foot_pos = inner.find("slide-foot")
    if title_pos < 0 or fig_pos < 0 or foot_pos < 0:
        problems.append(f"slide {n} is missing part of the reading order "
                        f"title → exhibit → source (FR-075)")
    elif take_pos >= 0:
        if not (title_pos < take_pos < fig_pos < foot_pos):
            problems.append(f"slide {n} does not read title → takeaway → exhibit → "
                            f"source (FR-075)")
    elif not (title_pos < fig_pos < foot_pos):
        problems.append(f"slide {n} does not read title → exhibit → source (FR-075)")
    if re.search(r"<ul\b", inner, re.I) and not figures:
        problems.append(f"slide {n} is bullet-only (FR-073)")
    return problems


def _gate_divider(n: int, inner: str, planned: dict, front: dict) -> list[str]:
    problems: list[str] = []
    conclusion = str((front.get("sections") or {}).get(planned["section"]) or
                     planned.get("conclusion") or "")
    m = re.search(r'<h2\b[^>]*class="[^"]*slide-title[^"]*"[^>]*>(.*?)</h2>',
                  inner, re.S | re.I)
    if not m:
        problems.append(f"divider {n} carries no section conclusion (FR-074)")
    else:
        text = _text(m.group(1))
        a, b = _norm(text), _norm(conclusion)
        if not a or not b or len(a & b) / len(a | b) < 0.8:
            problems.append(f"divider {n} does not state its section conclusion "
                            f"(FR-074): {text!r} vs {conclusion!r}")
    return problems


def _gate_exec_summary(n: int, inner: str, front: dict) -> list[str]:
    problems: list[str] = []
    thought = re.search(r'data-governing-thought\b[^>]*>(.*?)</', inner, re.S | re.I)
    if not thought or not _text(thought.group(1)):
        problems.append(f"executive summary {n} has no governing thought (FR-074)")
    else:
        a = _norm(_text(thought.group(1)))
        b = _norm(str(front.get("governing_thought") or ""))
        if a and b and len(a & b) / len(a | b) < 0.8:
            problems.append(f"executive summary {n} governing thought does not match "
                            f"deck/front-matter.json (FR-079)")
    pillars = re.findall(r'data-pillar\b[^>]*data-section="([^"]+)"', inner, re.I)
    if not 3 <= len(pillars) <= 4:
        problems.append(f"executive summary {n} carries {len(pillars)} pillar tiles; "
                        f"3–4 are required (FR-074)")
    if len(pillars) != len(set(pillars)):
        problems.append(f"executive summary {n} maps two pillars to the same "
                        f"section; each pillar maps to exactly one section "
                        f"(FR-074)")
    fm_sections = [p.get("section") for p in front.get("pillars") or []
                   if isinstance(p, dict)]
    if pillars != fm_sections:
        problems.append(f"executive summary {n} pillars do not match "
                        f"deck/front-matter.json")
    return problems


def gate_notes(thesis: Path, plan: dict) -> list[str]:
    p = thesis / "deck" / "speaker-notes.md"
    if not p.is_file():
        return ["deck/speaker-notes.md not found — every content slide needs a "
                "narration entry (FR-080)"]
    text = p.read_text(encoding="utf-8")
    entries = {int(m.group(1)): m.group(2)
               for m in re.finditer(r"^##\s+Slide\s+(\d+)\b[^\n]*\n(.*?)(?=^##\s|\Z)",
                                    text, re.S | re.M)}
    problems: list[str] = []
    content = {s["number"] for s in plan.get("slides") or []
               if s.get("kind") == "content"}
    for n in sorted(content - set(entries)):
        problems.append(f"speaker notes are missing content slide {n} (FR-080)")
    for n in sorted(set(entries) - {s["number"] for s in plan.get("slides") or []}):
        problems.append(f"speaker notes name slide {n}, which is not in the plan")
    for n, body in entries.items():
        if _words(body) < 12:
            problems.append(f"speaker-note for slide {n} is too short to narrate")
    return problems


def gate_template_and_output(thesis: Path, plan: dict, *,
                             check_output: bool = True) -> list[str]:
    problems: list[str] = []
    if not TEMPLATE.is_file():
        return [f"deck template missing: {TEMPLATE}"]
    template = TEMPLATE.read_text(encoding="utf-8")
    if "<!-- DECK_SLIDES -->" not in template:
        problems.append("deck template has no <!-- DECK_SLIDES --> injection point")
    if "size: 10in 5.625in" not in template:
        problems.append("deck template does not declare the 720 × 405 pt page box")
    if not TOKENS.is_file():
        problems.append(f"design tokens missing: {TOKENS}")
    out = thesis / "deck-report.html"
    if check_output and out.is_file():
        html = out.read_text(encoding="utf-8")
        numbers = [int(n) for n in re.findall(r'data-slide="(\d+)"', html)]
        expected = list(range(1, len(plan["slides"]) + 1))
        if 'data-view-pages="view-pages"' in html:
            # FR-095: the assembler-owned sources appendix slide adds one slide
            # immediately before the disclaimer.
            expected.append(expected[-1] + 1)
        if numbers != expected:
            problems.append("assembled deck slide numbers are not contiguous 1..N")
        if 'class="slide cover"' not in html:
            problems.append("assembled deck has no cover slide")
        else:
            for cls, label in (("cover-title", "title"), ("cover-subtitle", "subtitle"),
                               ("cover-badge", "type badge"),
                               ("cover-tickers", "ticker identity"),
                               ("cover-dateline", "date"),
                               ("cover-compliance", "compliance notice")):
                m = re.search(rf'<[^>]*class="[^"]*\b{cls}\b[^"]*"[^>]*>(.*?)</',
                              html, re.S | re.I)
                text = _text(m.group(1)) if m else ""
                if not text or (cls == "cover-tickers" and text.strip() == "—"):
                    problems.append(f"deck cover has no {label} ({cls}) (FR-085)")
        slide_tags = re.findall(r'<section\b[^>]*class="[^"]*\bslide\b[^"]*"[^>]*>',
                                html, re.I)
        if not slide_tags or "disclaimer" not in slide_tags[-1]:
            problems.append("the final slide is not the disclaimer (FR-086)")
        if 'class="slide disclaimer"' not in html:
            problems.append("assembled deck has no final disclaimer slide")
        else:
            m = re.search(r'<section[^>]*class="[^"]*disclaimer[^"]*"[^>]*>(.*?)</section>',
                          html, re.S | re.I)
            if m and len(_text(m.group(1))) < 200:
                problems.append("the final disclaimer slide is too short to carry "
                                "the canonical clause set")
    return problems


def gate_deck_citations(body: str, plan: dict, sources: dict) -> list[str]:
    """`deck-citations` (FR-095): when the deck cites view-page links at all,
    every content slide's exhibit source line carries a pack-backed one."""
    if not vp.find_urls(body):
        return []
    pack_urls = {str(v.get("url")) for v in (sources or {}).get("view_pages", [])}
    problems: list[str] = []
    for attrs, inner in _sections(body):
        cls = (attrs.get("class") or "").split()
        if "slide" not in cls or "content" not in cls:
            continue
        n = attrs.get("data-slide") or "?"
        fig = re.search(
            r'<figure\b[^>]*class="[^"]*slide-exhibit[^"]*"[^>]*>.*?</figure>',
            inner, re.S | re.I)
        if not fig:
            continue  # the exhibit gate already names the missing exhibit
        links = vp.find_urls(fig.group(0))
        if not links:
            problems.append(
                f"slide {n} exhibit source line carries no view-page link for its "
                f"data surface (FR-095)")
        elif not any(u in pack_urls for u in links):
            problems.append(
                f"slide {n} exhibit source line carries a view-page link that is "
                f"not backed by the pack (FR-095)")
    return problems


def validate(thesis: Path, *, check_output: bool = True) -> list[str]:
    thesis = Path(thesis).resolve()
    decl = rv._load_declared(thesis)
    _doc, type_def, _registry = decl
    plan = load_plan(thesis)
    front = load_front_matter(thesis)
    body_path = thesis / "deck" / "body.html"
    if not body_path.is_file():
        raise DeckError("deck/body.html not found — author the slides after the "
                        "slide plan is final")
    body = body_path.read_text(encoding="utf-8")
    sources = vp.sources_for(thesis)
    problems = gate_plan(plan, type_def)
    problems += gate_front_matter(front, plan, thesis)
    problems += gate_body(body, plan, front)
    problems += gate_notes(thesis, plan)
    problems += gate_template_and_output(thesis, plan, check_output=check_output)
    # FR-095: the same anti-fabrication and coverage gates apply to the deck.
    problems += vp.gate_antifabrication(body, sources)
    problems += vp.gate_coverage(body, sources, exhibit_source_attr=False)
    problems += gate_deck_citations(body, plan, sources)
    if str(plan.get("deck_type")) != str(type_def.get("id")):
        problems.append(f"slide plan deck_type {plan.get('deck_type')!r} does not "
                        f"match the declared report type {type_def.get('id')!r}")
    return problems


def _token_css() -> str:
    tokens = json.loads(TOKENS.read_text(encoding="utf-8"))
    c = tokens.get("color", {})
    f = tokens.get("font", {})
    return (":root{"
            f"--font-body:{f.get('body', 'Georgia, serif')};"
            f"--font-mono:{f.get('mono', 'monospace')};"
            f"--color-primary:{c.get('primary', '#dcaf3e')};"
            f"--color-accent:{c.get('accent', '#1e2a4a')};"
            f"--color-primary-foreground:{c.get('primary_foreground', '#080b14')};"
            f"--color-accent-foreground:{c.get('accent_foreground', '#f0ede3')};"
            f"--color-rule:{c.get('rule', '#3D5080')};"
            f"--color-muted:{c.get('muted', '#6B6880')};"
            f"--color-muted-on-dark:{c.get('muted_on_dark', '#B5B0A5')};"
            f"--color-paper:{c.get('paper', '#FAF8F4')};"
            f"--color-paper-tint:{c.get('paper_tint', '#F4F1EA')};"
            f"--color-body-text:{c.get('body_text', '#4A4760')};"
            f"--color-table-rule:{c.get('table_rule', '#D8D4C8')};"
            f"--deck-title-pt:{tokens.get('deck', {}).get('title_pt', 22)}pt;"
            f"--deck-body-pt:{tokens.get('deck', {}).get('body_pt', 11)}pt;"
            f"--deck-label-pt:{tokens.get('deck', {}).get('label_pt', 7.5)}pt;"
            "}")


def _cover_slide(thesis: Path, front: dict, facts: dict, type_def: dict,
                 total: int, generated_at: str) -> str:
    cover = front.get("cover") or {}
    title = str(cover.get("title") or facts.get("name") or thesis.name)
    subtitle = str(cover.get("subtitle") or facts.get("claim") or "")
    ticker, _name = rv._primary_ticker(facts)
    logo_html, _source = rv._logo(thesis, ticker)
    universe = facts.get("universe") or []
    tickers = " · ".join(t for t, _w in universe[:20]) or "—"
    company = _name or facts.get("name") or thesis.name
    as_of = rv.research_as_of(thesis, facts, front, generated_at[:10])
    compliance = str(cover.get("compliance") or
                     "Informational analysis only; see the final slide for the full "
                     "disclaimer.")
    return f'''<section class="slide cover" data-slide="1" data-kind="cover">
  <div class="cover-kicker">agentii · {_html.escape(str(type_def.get("badge", "REPORT")))}</div>
  <div><span class="cover-badge">{_html.escape(str(type_def.get("badge", "REPORT")))}</span></div>
  <h1 class="cover-title">{_html.escape(title)}</h1>
  <p class="cover-subtitle">{_html.escape(subtitle)}</p>
  <div class="cover-identity">
    <div class="cover-logo-wrap">{logo_html}</div>
    <div><div class="cover-company">{_html.escape(company)}</div>
    <div class="cover-tickers">{_html.escape(tickers)}</div></div>
  </div>
  <div class="cover-dateline">As of {_html.escape(as_of)} · generated {_html.escape(generated_at)} · {total} slides</div>
  <div class="cover-contact">publisher@agentii.ai · www.agentii.ai</div>
  <div class="cover-compliance">{_html.escape(compliance)}</div>
</section>'''


def _disclaimer_slide(thesis: Path, facts: dict, generated_at: str, total: int) -> str:
    workspace = thesis.parent.parent.name if thesis.parent.name == "theses" else thesis.parent.name
    body = (sr._disclaimer_body(thesis)
            .replace("[WORKSPACE]", _html.escape(workspace))
            .replace("[AS_OF]", _html.escape(str(facts.get("as_of") or "—")))
            .replace("[GENERATED]", _html.escape(generated_at)))
    unfilled = sorted(set(sr._UNFILLED_RE.findall(body)))
    if unfilled:
        raise DeckError(f"disclaimer has unfilled placeholders {unfilled}")
    return (f'<section class="slide disclaimer" data-slide="{total}" '
            f'data-kind="disclaimer"><h2>Important disclosures</h2>{body}</section>')


def assemble_deck(thesis: Path, out_path: Path | None = None) -> Path:
    thesis = Path(thesis).resolve()
    # Assembly rebuilds the deliverable: the previous deck-report.html is not an
    # input, so a plan change must not be blocked by the stale output's shape.
    problems = validate(thesis, check_output=False)
    if problems:
        raise DeckError("deck gate failed:\n- " + "\n- ".join(problems))
    plan = load_plan(thesis)
    front = load_front_matter(thesis)
    _doc, type_def, registry = rv._load_declared(thesis)
    body = sr.render_chart_tokens(
        (thesis / "deck" / "body.html").read_text(encoding="utf-8"),
        thesis, viewport="slide")
    body = sr._auto_numeric_tables(body)
    facts = sr._header_facts(thesis)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = len(plan["slides"])
    sources = vp.sources_for(thesis)
    # FR-095: the assembler-owned sources appendix slide sits immediately before
    # the disclaimer slide (not a content section).
    appendix_slide = ""
    if vp.find_urls(body):
        appendix_slide = vp.render_deck_appendix(body, sources, slide_no=total)
        if appendix_slide:
            total += 1
    slides = _cover_slide(thesis, front, facts, type_def, total, generated_at)
    slides += "\n" + body.strip() + "\n"
    slides += appendix_slide
    slides += _disclaimer_slide(thesis, facts, generated_at, total)
    template = TEMPLATE.read_text(encoding="utf-8")
    if "/* @design-tokens */" not in template:
        raise DeckError("deck template has no design-token marker")
    html = template.replace("/* @design-tokens */", _token_css(), 1)
    html = html.replace("<!-- DECK_SLIDES -->", slides)
    if "<!-- DECK_SLIDES -->" in html:
        raise DeckError("deck template has no DECK_SLIDES placeholder")
    fm_hash = hashlib.sha256(
        (thesis / "deck" / "front-matter.json").read_bytes()).hexdigest()
    attrs = (f'<body data-artifact="deck" data-template-version="{TEMPLATE_VERSION}" '
             f'data-registry-version="{registry["registry_version"]}" '
             f'data-design-token-version="'
             f'{json.loads(TOKENS.read_text())["version"]}" '
             f'data-body-hash="{body_hash(thesis)}" '
             f'data-front-matter-hash="{fm_hash}" '
             f'data-slide-plan-hash="{plan_hash(thesis)}" '
             f'data-citation-family-version="{vp.families_version()}">')
    if '<body data-artifact="deck">' not in html:
        raise DeckError("deck template body tag changed; the assembler cannot "
                        "inject the body/front-matter/slide-plan pins")
    html = html.replace('<body data-artifact="deck">', attrs, 1)
    # The deck's geometry and overflow are measured on real layout when Chrome
    # exists; the manifest records which method ran. A measured failure refuses
    # the deliverable instead of writing a deck that clips on slide 9.
    method = "engine"
    import measure_report
    try:
        measured = measure_report.measure_html(html, "deck")
    except measure_report.MeasureError:
        measured = None
    if measured is not None:
        method = "chrome-measured"
        if measured.get("problems"):
            raise DeckError("deck layout gate failed:\n- "
                            + "\n- ".join(measured["problems"]))
    path = out_path or (thesis / "deck-report.html")
    sr._write_generated(path, html)
    _logo_source = rv._logo(thesis, rv._primary_ticker(facts)[0])[1]
    rd_path = thesis / "deck" / "readability.json"
    if rd_path.is_file():
        try:
            rd = json.loads(rd_path.read_text(encoding="utf-8"))
        except ValueError:
            rd = {}
    else:
        rd = {}
    manifest = {
        "report_id": f"{thesis.name}::{type_def['id']}::deck",
        "thesis_id": thesis.name,
        "format": "deck",
        "report_type": {"id": type_def["id"], "version": type_def["version"]},
        "registry_version": registry["registry_version"],
        "template_version": TEMPLATE_VERSION,
        "design_token_version": json.loads(TOKENS.read_text())["version"],
        "sources_hash": sr.sources_hash(thesis),
        "body_hash": body_hash(thesis),
        "front_matter_hash": hashlib.sha256(
            (thesis / "deck" / "front-matter.json").read_bytes()).hexdigest(),
        "slide_plan_hash": plan_hash(thesis),
        "as_of": rv.research_as_of(thesis, facts, front, generated_at[:10]),
        "generated_at": generated_at,
        "logo_source": _logo_source,
        "exhibit_count": len(re.findall(
            r'<figure\b[^>]*\bdata-exhibit(?:\s|=|>)', body, re.I)),
        "slide_count": total,
        "slide_budget": (type_def.get("deck_variant") or {}).get("slide_budget"),
        "speaker_notes": "speaker-notes.md",
        "readability": {"score": rd.get("score"), "previous": rd.get("previous"),
                        "explanation": str(rd.get("explanation") or (
                            "recorded by score_report_readability.py"
                            if rd.get("score") else "deck scored tier not run"))},
        "overflow_check": {"method": method, "pages": total},
        "view_page_citations": vp.manifest_block(body, sources),
        "status": "delivered",
    }
    schema = json.loads((ROOT / "contracts" / "report-manifest.schema.json")
                        .read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(manifest),
                    key=lambda e: list(e.path))
    if errors:
        raise DeckError("deck manifest does not conform to the schema: "
                        + "; ".join(e.message for e in errors))
    sr._write_generated(thesis / "deck" / "manifest.json",
                        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    return path


def main(argv: list[str] | None = None) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="check_deck.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("--thesis", required=True)
    a = sub.add_parser("assemble")
    a.add_argument("--thesis", required=True)
    args = p.parse_args(argv)
    try:
        if args.cmd == "validate":
            problems = validate(Path(args.thesis))
            if problems:
                print("deck gate failed:\n- " + "\n- ".join(problems), file=sys.stderr)
                return 2
            print("OK deck")
            return 0
        print(f"OK {assemble_deck(Path(args.thesis))}")
        return 0
    except DeckError as exc:
        print(exc, file=sys.stderr)
        return 1 if "not found" in str(exc) else 2


if __name__ == "__main__":
    sys.exit(main())
