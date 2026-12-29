"""072/073 design parity: one token source, two renderers (FR-150–FR-157).

072 renders HTML slides from `deck-report.html`; 073 renders native PPTX. Both
consume the same token document. This module injects the token CSS variables into
072's template and normalises the two outputs for a side-by-side comparison.
"""
from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path
from typing import Mapping

from .paths import UsageError, kit_root

TEMPLATE_072 = "plugins/vertical-plugins/scenarios/templates/deck-report.html"
TOKENS_MARKER = "/* @design-tokens */"
SLIDES_MARKER = "<!-- DECK_SLIDES -->"
# 072 HTML and 073 PPTX are different renderers of one plan; SC-026 asks for a
# normalized side-by-side review, not pixel identity. The floor catches gross
# layout/theme drift while tolerating font rasterisation and text-flow variance.
CROSS_FORMAT_THRESHOLD = 0.90


def css_variables(tokens: Mapping) -> str:
    lines = [":root {"]
    for role, value in tokens["color"].items():
        lines.append(f"  --color-{role.replace('_', '-')}: {value};")
    for role, value in tokens["font"].items():
        if isinstance(value, str):
            lines.append(f"  --font-{role}: {value};")
    for role, value in tokens["deck"]["roles"].items():
        lines.append(f"  --{role.replace('_', '-')}: {value}pt;")
    for role, value in tokens["deck"]["spacing"].items():
        lines.append(f"  --{role.replace('_', '-')}: {value}pt;")
    lines.append("}")
    return "\n".join(lines)


def _default_slides(tokens: Mapping, title: str) -> str:
    return f"""
<section class="slide cover" data-slide="1">
  <div class="cover-logo-wordmark">AGENTII</div>
  <h1 class="cover-title">{title}</h1>
  <div class="cover-dateline">Design parity fixture</div>
</section>
<section class="slide disclaimer" data-slide="2">
  <h2>Important information</h2>
  <p>For discussion only. Not investment advice.</p>
</section>
"""


def _format_number(value, fmt: str) -> str:
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, (int, float)):
        if "%" in str(fmt):
            return f"{float(value) * 100:.1f}%"
        if float(value).is_integer():
            return f"{float(value):,.0f}"
        return f"{float(value):,.1f}"
    return str(value)


def _table_html(table: Mapping) -> str:
    columns = [str(column) for column in table.get("columns") or []]
    row_formats = table.get("row_number_formats") or []
    header = "".join(f"<th>{column}</th>" for column in columns)
    rows = []
    for index, row in enumerate(table.get("rows") or []):
        fmt = row_formats[index] if index < len(row_formats) else ""
        cells = []
        for position, value in enumerate(row):
            css = "num" if position else ""
            cells.append(f'<td class="{css}">{_format_number(value, fmt)}</td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def slides_html_for_spec(spec: Mapping) -> str:
    """Render 072 HTML slides from the same slide plan the PPTX consumes."""
    from html import escape

    slides = sorted(spec.get("slides") or [], key=lambda slide: slide["slide_index"])
    total = len(slides)
    sections = {section["id"]: section for section in spec.get("sections") or []}
    tables = {table["id"]: table for table in spec.get("tables") or []}
    deck_title = escape(str(spec.get("title", "")))
    pieces: list[str] = []
    for slide in slides:
        index = slide["slide_index"]
        kind = slide["kind"]
        title = escape(str(slide.get("title", "")))
        message = escape(str(slide.get("message", "")))
        section_name = escape(str(sections.get(slide.get("section"), {}).get("id", "")))
        head = (
            '<div class="slide-head">'
            f'<span class="deck-title">{deck_title}</span>'
            f'<span class="section-indicator">{section_name.replace("_", " ").title()}</span>'
            f'<span class="slide-number">{index}/{total}</span>'
            "</div>"
        )
        if kind == "cover":
            pieces.append(
                f'<section class="slide cover" data-slide="{index}">'
                '<div class="cover-kicker">AGENTII</div>'
                f'<div class="cover-badge">{escape(str(spec.get("deck_type", "deck"))).upper()}</div>'
                f'<h1 class="cover-title">{title}</h1>'
                f'<p class="cover-subtitle">{message}</p>'
                '<div class="cover-identity"><span class="cover-logo-wordmark">AGENTII</span>'
                f'<span class="cover-company">{escape(str(spec.get("primary_ticker", "")))}</span></div>'
                f'<div class="cover-tickers">{escape(str(spec.get("primary_ticker", "")))}</div>'
                f'<div class="cover-dateline">{escape(str(spec.get("as_of_date", "")))}</div>'
                f'<div class="cover-compliance">{escape(str(spec.get("subtitle", "")))}</div>'
                "</section>"
            )
        elif kind == "executive_summary":
            tiles = []
            for section in (spec.get("sections") or [])[:3]:
                tiles.append(
                    '<div class="pillar-tile">'
                    f'<b>{escape(str(section.get("pillar_ref", section["id"])))}</b>'
                    f'<span>{escape(str(section.get("conclusion", "")))}</span>'
                    f'<span class="pillar-ref">{escape(section["id"].replace("_", " ").title())}</span>'
                    "</div>"
                )
            pieces.append(
                f'<section class="slide executive_summary" data-slide="{index}">{head}'
                f'<h1 class="slide-title">{title}</h1>'
                f'<p class="governing-thought">{message}</p>'
                f'<div class="pillar-tiles">{"".join(tiles)}</div></section>'
            )
        elif kind == "divider":
            number = 1 + [s["id"] for s in spec.get("sections") or []].index(slide["section"])
            pieces.append(
                f'<section class="slide divider" data-slide="{index}">{head}'
                f'<div class="divider-number">SECTION {number:02d}</div>'
                f'<h1 class="divider-title">{title}</h1>'
                f'<p class="cover-compliance">{message}</p></section>'
            )
        elif kind == "content":
            exhibits = "".join(
                f'<figure class="slide-exhibit">{_table_html(tables[table_id])}</figure>'
                for table_id in slide.get("table_ids") or []
                if table_id in tables
            )
            if not exhibits and slide.get("chart_ids"):
                exhibits = '<figure class="slide-exhibit"><div style="height:300px;background:#F4F1EA"></div><figcaption>Native chart</figcaption></figure>'
            footer = escape(str(slide.get("source_footer", "")))
            pieces.append(
                f'<section class="slide content" data-slide="{index}">{head}'
                f'<h1 class="slide-title">{title}</h1>'
                f'<p class="slide-takeaway">{message}</p>'
                f'<div class="slide-body">{exhibits}</div>'
                f'<div class="slide-foot"><span class="source">{footer}</span>'
                f'<span class="page-number">{index}/{total}</span></div></section>'
            )
        else:
            pieces.append(
                f'<section class="slide {escape(kind)}" data-slide="{index}">{head}'
                f'<h1>{title}</h1><p>{message}</p></section>'
            )
    return "\n".join(pieces)


def render_072_deck(tokens: Mapping, out_path: str | Path, *, title: str = "Design parity", slides_html: str | None = None) -> Path:
    """Regenerate 072's HTML deck with the provided token document."""
    template_path = kit_root() / TEMPLATE_072
    if not template_path.is_file():
        raise UsageError(f"072 deck template not found: {TEMPLATE_072}")
    html = template_path.read_text(encoding="utf-8")
    if TOKENS_MARKER not in html or SLIDES_MARKER not in html:
        raise UsageError("072 deck template is missing its injection markers")
    html = html.replace(TOKENS_MARKER, css_variables(tokens))
    html = html.replace(SLIDES_MARKER, slides_html or _default_slides(tokens, title))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


def normalized(tokens: Mapping) -> dict:
    """The comparable surface shared by the HTML and PPTX renderers."""
    return {
        "primary": tokens["color"]["primary"].lower(),
        "accent": tokens["color"]["accent"].lower(),
        "paper": tokens["color"]["paper"].lower(),
        "body_text": tokens["color"]["body_text"].lower(),
        "font_body": tokens["font"]["body"],
        "font_mono": tokens["font"]["mono"],
        "slide_width_pt": tokens["deck"]["slide_width_pt"],
        "slide_height_pt": tokens["deck"]["slide_height_pt"],
        "title_pt": tokens["deck"]["title_pt"],
        "body_pt": tokens["deck"]["body_pt"],
        "margin_pt": tokens["deck"]["margin_pt"],
    }


def compare(tokens_a: Mapping, tokens_b: Mapping) -> dict:
    left = normalized(tokens_a)
    right = normalized(tokens_b)
    differences = {key: {"a": left[key], "b": right[key]} for key in left if left[key] != right[key]}
    return {"match": not differences, "differences": differences, "surface": left}



def _render_report_module():
    path = kit_root() / "scripts" / "render_report.py"
    if not path.is_file():
        raise UsageError("072 render_report.py is not available")
    spec = importlib.util.spec_from_file_location("agentii_render_report_072", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def render_pair(html: str | Path, deck: str | Path, out_dir: str | Path) -> dict:
    """Render 072's HTML deck and 073's PPTX, then compare normalized PNGs.

    Missing Chrome/LibreOffice is reported as `not_run`, never as a pass.
    """
    from . import render as office_render, render_similarity

    out = Path(out_dir)
    thesis = out / "thesis"
    thesis.mkdir(parents=True, exist_ok=True)
    html_path = Path(html)
    shutil.copyfile(html_path, thesis / "deck-report.html")
    try:
        manifest = _render_report_module().render_deck(thesis, out=out / "html-render")
    except Exception as exc:
        return {"ok": False, "status": "not_run", "reason": f"072 render unavailable: {type(exc).__name__}: {exc}"}
    office = office_render.render_artifact(deck, format="png", out_dir=out / "pptx-render")
    if not office.get("ok"):
        return {"ok": False, "status": "not_run", "reason": f"073 render unavailable: {office.get('reason')}"}
    comparison = render_similarity.compare_directories(
        out / "html-render", out / "pptx-render", threshold=CROSS_FORMAT_THRESHOLD
    )
    return {
        "status": "rendered",
        "ok": comparison["ok"],
        "comparison": comparison,
        "slides_072": manifest.get("slide_count"),
        "threshold": CROSS_FORMAT_THRESHOLD,
    }


def measure_spec_parity(
    spec_path: str | Path,
    model_path: str | Path,
    out_dir: str | Path,
    *,
    template_ref: str | None = None,
) -> dict:
    """Build the 073 deck and the 072 HTML from one slide plan, then measure."""
    import json

    from . import manifest as mf, pptx_build, pptx_tokens

    spec_path = Path(spec_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    deck = pptx_build.build_deck(
        spec_path=spec_path,
        out_path=out / "deck.pptx",
        model_path=model_path,
        template_ref=template_ref,
        overwrite=True,
    )
    tokens = pptx_tokens.load_tokens()
    html = render_072_deck(
        tokens,
        out / "deck-072.html",
        title=spec["title"],
        slides_html=slides_html_for_spec(spec),
    )
    result = render_pair(html, deck["artifact"], out / "pair")
    result.update(
        {
            "spec": spec_path.name,
            "spec_hash": mf.sha256_file(spec_path),
            "deck": Path(deck["artifact"]).name,
            "deck_hash": mf.sha256_file(deck["artifact"]),
            "template": (spec.get("template") or {}).get("id"),
            "tokens_version": tokens["version"],
            "slide_count": len(spec.get("slides") or []),
        }
    )
    return result
