"""Native PPTX deck construction from a slide plan (FR-070–FR-080, FR-099)."""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Mapping, Sequence

import jsonschema
import yaml
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from . import KERNEL_VERSION, manifest as mf, model_values, office_gates as og, pitch_argument, pptx_blocks, pptx_check, pptx_objects, pptx_theme, pptx_tokens, template_ingest
from .office_gates import GateResult, GateRunner
from .paths import (
    GateError,
    UsageError,
    contracts_dir,
    ensure_within,
    kit_root,
    quarantine_dir,
    workspace_root,
)
from .render import persist_render, render_artifact
from .template_registry import TemplateRegistry

SPEC_SCHEMA = "deck-spec.schema.json"
KIND_LAYOUT = {
    "cover": "title",
    "executive_summary": "executive-summary",
    "divider": "section",
    "content": "content",
    "appendix": "appendix",
    "disclaimer": "disclaimer",
}


def _schema() -> dict:
    path = contracts_dir() / SPEC_SCHEMA
    if not path.is_file():
        raise UsageError(f"deck schema not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_spec(path: str | Path) -> dict:
    path = Path(path)
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UsageError(f"{path.name}: invalid JSON: {exc}") from exc
    try:
        jsonschema.Draft202012Validator(_schema()).validate(spec)
    except jsonschema.ValidationError as exc:
        location = "/".join(str(part) for part in exc.absolute_path) or "<root>"
        raise UsageError(f"{path.name}: schema violation at {location}: {exc.message}") from exc
    validate_semantics(spec)
    return spec


# Block types the builder renders as a native exhibit. ``bullets`` supports an
# exhibit but cannot be the only one (FR-074 forbids bullets-only slides).
EXHIBIT_BLOCKS = {"kpi_cards", "timeline", "diagram"}


def _block_exhibit(slide: Mapping) -> bool:
    return any(
        block.get("type") in EXHIBIT_BLOCKS
        or (block.get("type") in {"table", "chart"} and block.get("ref"))
        for block in slide.get("content_blocks") or []
    )


def _table_by_id(spec: Mapping, table_id: str) -> Mapping:
    return next(table for table in spec.get("tables") or [] if table["id"] == table_id)


def _table_cards(table: Mapping, limit: int = 6) -> list[dict]:
    """Turn a two-column metric/value table into KPI cards."""
    rows = list(table.get("rows") or [])[:limit]
    column_formats = table.get("number_formats") or []
    row_formats = table.get("row_number_formats") or []
    default_pattern = column_formats[1] if len(column_formats) > 1 else None
    cards = []
    for index, row in enumerate(rows):
        if not row:
            continue
        pattern = row_formats[index] if index < len(row_formats) else default_pattern
        value = row[1] if len(row) > 1 else ""
        label = row[0] if row else ""
        cards.append({"value": pptx_objects._format_cell(value, pattern), "label": str(label)})
    return cards


def validate_semantics(spec: Mapping) -> None:
    slides = sorted(spec.get("slides") or [], key=lambda slide: slide["slide_index"])
    indices = [slide["slide_index"] for slide in slides]
    if indices != list(range(1, len(slides) + 1)):
        raise UsageError("slide_index values must be contiguous from 1")
    if slides and slides[-1]["kind"] != "disclaimer":
        raise UsageError("the final slide must be a disclaimer")
    section_ids = {section["id"] for section in spec.get("sections") or []}
    for slide in slides:
        if slide["kind"] == "content":
            if slide.get("section") not in section_ids:
                raise UsageError(f"slide {slide['slide_index']} references unknown section {slide.get('section')}")
            if not slide.get("exhibit_ref"):
                raise UsageError(f"slide {slide['slide_index']} has no exhibit_ref")
            if not slide.get("table_ids") and not slide.get("chart_ids") and not _block_exhibit(slide):
                raise UsageError(f"slide {slide['slide_index']} has no native exhibit")
            if not slide.get("binding_refs"):
                raise UsageError(f"slide {slide['slide_index']} has no binding_refs")
            if not slide.get("trace_refs"):
                raise UsageError(f"slide {slide['slide_index']} has no trace_refs")
        if slide["kind"] == "divider" and slide.get("section") not in section_ids:
            raise UsageError(f"divider {slide['slide_index']} references unknown section")
    table_ids = [table["id"] for table in spec.get("tables") or []]
    chart_ids = [chart["id"] for chart in spec.get("charts") or []]
    binding_ids = [binding["id"] for binding in spec.get("bindings") or []]
    if len(table_ids) != len(set(table_ids)) or len(chart_ids) != len(set(chart_ids)):
        raise UsageError("table and chart ids must be unique")
    if len(binding_ids) != len(set(binding_ids)):
        raise UsageError("binding ids must be unique")
    for slide in slides:
        for binding in slide.get("binding_refs") or []:
            if binding not in binding_ids:
                raise UsageError(f"slide {slide['slide_index']} references unknown binding {binding}")
        for table_id in slide.get("table_ids") or []:
            if table_id not in table_ids:
                raise UsageError(f"slide {slide['slide_index']} references unknown table {table_id}")
        for chart_id in slide.get("chart_ids") or []:
            if chart_id not in chart_ids:
                raise UsageError(f"slide {slide['slide_index']} references unknown chart {chart_id}")
        for block in slide.get("content_blocks") or []:
            ref = block.get("ref")
            if block.get("type") == "table" and ref and ref not in table_ids:
                raise UsageError(f"slide {slide['slide_index']} references unknown table block {ref}")
            if block.get("type") == "chart" and ref and ref not in chart_ids:
                raise UsageError(f"slide {slide['slide_index']} references unknown chart block {ref}")


def _resolve_template(
    spec: Mapping,
    template_ref: str | None,
    warnings: list[str],
    workspace: Path | None = None,
):
    if template_ref:
        candidate = Path(template_ref)
        if candidate.suffix.lower() in {".pptx", ".potx"}:
            if candidate.is_absolute():
                raise UsageError(f"absolute paths are rejected: {template_ref}")
            root = (workspace or workspace_root()).resolve()
            candidate = (root / candidate).resolve()
            ensure_within(candidate, root)
            if not candidate.is_file():
                raise UsageError(f"supplied template does not exist: {template_ref}")
            profile = template_ingest.ingest_pptx(candidate)
            from .template_registry import TemplateEntry

            warnings.append(f"template path supplied: {candidate.name}; profile extracted")
            return TemplateEntry(
                id=f"path-{candidate.stem}",
                version="1.0.0",
                kind="pptx",
                owner="user",
                vertical="firm",
                tokens_version=str(spec.get("design_token_version", "1.2.0")),
                path=str(candidate),
                gates=[],
                status="active",
                description=f"supplied template profile: {len(profile.get('layouts') or [])} layouts",
            )
    registry = TemplateRegistry.load()
    declared = spec.get("template") or {}
    template_id = declared.get("id", "house-research-deck")
    version = declared.get("version")
    if template_ref:
        if "@" in template_ref:
            template_id, version = template_ref.split("@", 1)
        else:
            template_id = template_ref
    entry, substituted = registry.resolve_or_house(template_id, version, "pptx")
    if substituted:
        warnings.append(f"template {template_id} unavailable; house template {entry.id} substituted")
    if version and entry.version != version:
        raise GateError(f"template version mismatch: spec asks {version}, registry has {entry.version}")
    if entry.tokens_version != spec.get("design_token_version", entry.tokens_version):
        raise GateError(
            f"template {entry.id} was built for tokens {entry.tokens_version}, deck declares {spec.get('design_token_version')}"
        )
    return entry


def _section(spec: Mapping, section_id: str) -> Mapping:
    return next(section for section in spec["sections"] if section["id"] == section_id)


def _notes_for(spec: Mapping, index: int) -> tuple[str, list[str]]:
    for note in spec.get("speaker_notes") or []:
        if note["slide_index"] == index:
            return note["text"], list(note.get("trace_refs") or [])
    return "", []


def _footer_for(spec: Mapping, slide: Mapping) -> str:
    if slide.get("source_footer"):
        return slide["source_footer"]
    for footer in spec.get("source_footers") or []:
        if footer["slide_index"] == slide["slide_index"]:
            return footer["citation"]
    return ""


def _fill_title_placeholder(
    slide,
    tokens: Mapping,
    title: str,
    *,
    color_role: str = "primary_foreground",
    size_pt: float | None = None,
) -> bool:
    if slide.shapes.title is None:
        return False
    slide.shapes.title.text = title
    size = size_pt if size_pt is not None else tokens["deck"]["title_pt"]
    for paragraph in slide.shapes.title.text_frame.paragraphs:
        paragraph.alignment = PP_ALIGN.LEFT
        for run in paragraph.runs:
            run.font.name = pptx_tokens.font_major(tokens)
            run.font.size = Pt(pptx_tokens.scaled_pt(tokens, size))
            run.font.color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, color_role))
            run.font.bold = True
    return True


def _paint_slide(slide, tokens: Mapping, color_role: str) -> None:
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, color_role))


def _fill_body_placeholder(slide, tokens: Mapping, message: str) -> bool:
    """Fill a template body/object placeholder when the template supplies one."""
    for placeholder in slide.placeholders:
        if placeholder.placeholder_format.idx == 0:
            continue
        if not hasattr(placeholder, "text_frame"):
            continue
        placeholder.text_frame.text = message
        for paragraph in placeholder.text_frame.paragraphs:
            for run in paragraph.runs:
                run.font.name = pptx_tokens.font_minor(tokens)
                run.font.size = Pt(pptx_tokens.scaled_pt(tokens, tokens["deck"]["body_pt"]))
        return True
    return False


def _build_slide(presentation, layout, spec: Mapping, slide_spec: Mapping, tokens: Mapping, model_path, warnings, cached_values, *, fill_placeholders: bool = False, image_root: Path | None = None):
    slide = presentation.slides.add_slide(layout)
    kind = slide_spec["kind"]
    total = len(spec["slides"])
    index = slide_spec["slide_index"]
    notes_text, note_traces = _notes_for(spec, index)
    traces = list(dict.fromkeys(list(slide_spec.get("trace_refs") or []) + note_traces))
    if kind in {"cover", "executive_summary", "divider", "appendix", "disclaimer"}:
        _fill_title_placeholder(
            slide,
            tokens,
            slide_spec["title"],
            color_role=(
                "accent_foreground"
                if kind == "cover"
                else ("accent" if kind == "divider" else "primary_foreground")
            ),
            size_pt=(
                tokens["type_scale"]["cover_title_pt"]
                if kind == "cover"
                else tokens["deck"]["title_pt"]
            ),
        )
    if kind == "cover":
        _paint_slide(slide, tokens, "accent")
        lede = str(slide_spec.get("message") or "").strip()
        if lede:
            for placeholder in slide.placeholders:
                if placeholder.placeholder_format.idx != 1:
                    continue
                placeholder.text = lede
                placeholder.left = Inches(0.75)
                placeholder.top = Inches(3.7)
                placeholder.width = Inches(9.5)
                placeholder.height = Inches(0.8)
                for paragraph in placeholder.text_frame.paragraphs:
                    paragraph.alignment = PP_ALIGN.LEFT
                    for run in paragraph.runs:
                        run.font.name = pptx_tokens.font_major(tokens)
                        run.font.size = Pt(pptx_tokens.scaled_pt(tokens, tokens["type_scale"]["cover_lede_pt"]))
                        run.font.color.rgb = pptx_tokens.rgb(pptx_tokens.color(tokens, "accent_foreground"))
                        run.font.bold = False
                break
        pptx_objects.add_textbox(
            slide, x=0.55, y=0.45, w=6.0, h=0.3, text="AGENTII  ·  CONFIDENTIAL",
            font=pptx_tokens.font_minor(tokens), size_pt=pptx_tokens.role_pt(tokens, "cover_wordmark_pt"),
            color=pptx_tokens.color(tokens, "primary"),
        )
        pptx_objects.add_textbox(
            slide, x=0.55, y=5.9, w=9.0, h=0.3,
            text=spec.get("primary_ticker", ""),
            font=pptx_tokens.font_minor(tokens), size_pt=pptx_tokens.role_pt(tokens, "cover_tickers_pt"),
            color=pptx_tokens.color(tokens, "table_rule"),
        )
        pptx_objects.add_textbox(
            slide, x=0.55, y=6.25, w=9.0, h=0.3,
            text=spec.get("as_of_date", ""),
            font=pptx_tokens.font_minor(tokens), size_pt=pptx_tokens.role_pt(tokens, "cover_dateline_pt"),
            color=pptx_tokens.color(tokens, "table_rule"),
        )
        pptx_objects.add_textbox(
            slide, x=0.55, y=6.6, w=12.0, h=0.5,
            text=spec.get("subtitle") or "Prepared with the Agentii Office kernel. Editable PowerPoint.",
            font=pptx_tokens.font_major(tokens), size_pt=pptx_tokens.role_pt(tokens, "cover_compliance_pt"),
            color=pptx_tokens.color(tokens, "muted_on_dark"),
        )
    elif kind == "executive_summary":
        pptx_objects.add_nav_band(slide, tokens, "Executive summary", spec["title"])
        if fill_placeholders and _fill_body_placeholder(slide, tokens, slide_spec["message"]):
            pass
        else:
            pptx_objects.add_takeaway(slide, tokens, slide_spec["message"])
        pillars = []
        for section in spec["sections"][:3]:
            pillars.append({"title": section.get("pillar_ref") or section["id"].replace("_", " ").title(),
                            "body": section["conclusion"]})
        pptx_objects.add_pillar_tiles(slide, tokens, pillars)
        pptx_objects.add_page_number(slide, tokens, index, total)
    elif kind == "divider":
        _paint_slide(slide, tokens, "paper_tint")
        section = _section(spec, slide_spec["section"])
        pptx_objects.add_nav_band(slide, tokens, section["id"].replace("_", " "), spec["title"])
        number = [item["id"] for item in spec["sections"]].index(section["id"]) + 1
        title_shape = slide.shapes.title
        if title_shape is not None:
            title_shape.left = Inches(0.6)
            title_shape.top = Inches(3.2)
            title_shape.width = Inches(11.5)
            title_shape.height = Inches(1.0)
            for paragraph in title_shape.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.LEFT
                for run in paragraph.runs:
                    run.font.size = Pt(
                        pptx_tokens.scaled_pt(tokens, tokens["deck"]["roles"]["divider_title_pt"])
                    )
        pptx_objects.add_textbox(
            slide, x=0.6, y=0.9, w=2.5, h=2.2, text=f"{number:02d}",
            font=pptx_tokens.font_major(tokens), size_pt=pptx_tokens.scaled_pt(tokens, tokens["deck"]["roles"]["divider_number_pt"]),
            color=pptx_tokens.color(tokens, "primary"),
        )
        pptx_objects.add_textbox(
            slide, x=0.6, y=4.35, w=11.5, h=0.55, text=slide_spec["message"],
            font=pptx_tokens.font_major(tokens), size_pt=pptx_tokens.role_pt(tokens, "pillar_title_pt"),
            color=pptx_tokens.color(tokens, "accent"),
        )
        pptx_objects.add_page_number(slide, tokens, index, total)
        pptx_objects.add_textbox(
            slide, x=0.6, y=4.95, w=11.5, h=0.7, text=section["conclusion"],
            font=pptx_tokens.font_major(tokens), size_pt=pptx_tokens.role_pt(tokens, "pillar_body_pt"),
            color=pptx_tokens.color(tokens, "body_text"),
        )
    elif kind == "content":
        pptx_objects.add_nav_band(slide, tokens, slide_spec.get("section", ""), spec["title"])
        if not _fill_title_placeholder(slide, tokens, slide_spec["title"]):
            pptx_objects.add_title(slide, tokens, slide_spec["title"])
        if fill_placeholders and _fill_body_placeholder(slide, tokens, slide_spec["message"]):
            pass
        else:
            pptx_objects.add_takeaway(slide, tokens, slide_spec["message"])
        archetype = slide_spec.get("archetype")
        consensus = str(slide_spec.get("consensus_contrast") or "").strip()
        label_top = 2.02
        if archetype == "title_thesis" and consensus:
            pptx_blocks.add_consensus_callout(slide, tokens, consensus)
            label_top = 2.62
        label = str(slide_spec.get("exhibit_ref"))
        if archetype == "valuation" and slide_spec.get("valuation_method"):
            label = f"{label} · {str(slide_spec['valuation_method']).title()} valuation"
        pptx_objects.add_exhibit_label(slide, tokens, label, top=label_top)
        exhibit_y = 2.35 + (0.65 if (archetype == "title_thesis" and consensus) else 0.0)
        layout_shifted = bool(archetype == "title_thesis" and consensus)
        blocks = slide_spec.get("content_blocks") or []
        render_table_ids = list(dict.fromkeys(
            list(slide_spec.get("table_ids") or [])
            + [block["ref"] for block in blocks
               if block.get("type") == "table" and block.get("ref")]
        ))
        render_chart_ids = list(dict.fromkeys(
            list(slide_spec.get("chart_ids") or [])
            + [block["ref"] for block in blocks
               if block.get("type") == "chart" and block.get("ref")]
        ))
        consumed_tables: set[str] = set()
        added = 0

        if archetype == "company_snapshot":
            table_ids = render_table_ids
            cards: list[dict] = []
            if table_ids:
                table = _table_by_id(spec, table_ids[0])
                cards = _table_cards(table)
                if len(table.get("rows") or []) > len(cards):
                    warnings.append(
                        f"slide {index}: KPI grid shows the first {len(cards)} metrics; "
                        f"{len(table.get('rows') or []) - len(cards)} omitted"
                    )
                consumed_tables.add(table_ids[0])
            else:
                cards = [
                    {"value": block.get("value", ""),
                     "label": block.get("title") or block.get("text") or ""}
                    for block in blocks if block.get("type") == "kpi_cards"
                ]
            if cards:
                pptx_blocks.add_kpi_cards(slide, tokens, cards, y=exhibit_y)
                added += 1
        elif archetype == "catalyst":
            events = [block for block in blocks if block.get("observable_event")]
            if events:
                pptx_blocks.add_timeline(slide, tokens, events, y=max(3.95, exhibit_y + 1.55))
                added += 1
                exhibit_y = max(4.95, exhibit_y + 2.55)
                for table_id in render_table_ids:
                    table = _table_by_id(spec, table_id)
                    if len(table.get("columns") or []) <= 2 and len(table.get("rows") or []) <= 3:
                        consumed_tables.add(table_id)
        elif archetype == "pillar":
            bullets = [
                block.get("text") for block in blocks
                if block.get("type") == "bullets" and block.get("text")
            ]
            if bullets:
                has_table = bool(render_table_ids)
                card_title = next(
                    (block.get("title") for block in blocks
                     if block.get("type") == "bullets" and block.get("title")),
                    "Evidence",
                )
                pptx_blocks.add_bullet_cards(
                    slide, tokens,
                    [{"title": card_title, "bullets": bullets}],
                    y=exhibit_y, h=1.95, count_as_exhibit=not has_table,
                )
                if not has_table:
                    added += 1
                else:
                    layout_shifted = True
                exhibit_y += 2.15
        elif archetype == "returns_ask" and slide_spec.get("ask"):
            has_table = bool(render_table_ids)
            pptx_blocks.add_ask_strip(
                slide, tokens, slide_spec["ask"], y=exhibit_y,
                count_as_exhibit=not has_table,
            )
            if not has_table:
                added += 1
            exhibit_y += 1.22
        elif archetype in {"industry_context", "business_overview", "comparison"}:
            diagram = [
                block.get("text") for block in blocks
                if block.get("type") == "diagram" and block.get("text")
            ]
            bullets = [
                block.get("text") for block in blocks
                if block.get("type") == "bullets" and block.get("text")
            ]
            if diagram:
                pptx_blocks.add_flow_diagram(slide, tokens, diagram, y=exhibit_y + 0.9)
                added += 1
                exhibit_y += 2.6
            elif bullets:
                has_table = bool(render_table_ids)
                card_title = next(
                    (block.get("title") for block in blocks
                     if block.get("type") == "bullets" and block.get("title")),
                    "Supporting points",
                )
                pptx_blocks.add_bullet_cards(
                    slide, tokens,
                    [{"title": card_title, "bullets": bullets}],
                    y=exhibit_y, h=1.9, count_as_exhibit=not has_table,
                )
                if not has_table:
                    added += 1
                else:
                    layout_shifted = True
                exhibit_y += 2.05

        for table_id in render_table_ids:
            if table_id in consumed_tables:
                continue
            table_def = _table_by_id(spec, table_id)
            position = dict(table_def.get("position") or {})
            if added or layout_shifted:
                position["y"] = exhibit_y
                position["h"] = max(1.1, min(float(position.get("h", 2.2)), 6.62 - exhibit_y))
            pptx_objects.add_table(slide, {**table_def, "position": position}, tokens)
            added += 1
            exhibit_y = float(position.get("y", exhibit_y)) + float(position.get("h", 2.2)) + 0.1
        for chart_id in render_chart_ids:
            chart_def = next(chart for chart in spec.get("charts") or [] if chart["id"] == chart_id)
            data = (
                None
                if chart_def.get("image_exception")
                else pptx_objects.read_chart_data(chart_def, model_path, cached=cached_values)
            )
            position = dict(chart_def.get("position") or {})
            if added or layout_shifted:
                position["y"] = exhibit_y
                position["h"] = max(1.2, min(float(position.get("h", 2.4)), 6.62 - exhibit_y))
            pptx_objects.add_chart(
                slide,
                {**chart_def, "position": position,
                 "_image_root": str(image_root or Path.cwd())},
                data, tokens,
            )
            added += 1
            exhibit_y = float(position.get("y", exhibit_y)) + float(position.get("h", 2.4)) + 0.1
        if not added:
            warnings.append(f"slide {index}: no native exhibit rendered")
        footnotes = list(slide_spec.get("footnotes") or [])
        if archetype == "valuation" and slide_spec.get("assumptions"):
            footnotes.insert(0, f"Assumptions: {slide_spec['assumptions']}")
        if footnotes:
            pptx_blocks.add_footnotes(slide, tokens, footnotes)
        pptx_objects.add_source_footer(slide, tokens, _footer_for(spec, slide_spec))
        pptx_objects.add_page_number(slide, tokens, index, total)
    elif kind == "appendix":
        pptx_objects.add_nav_band(slide, tokens, "Appendix", spec["title"])
        pptx_objects.add_textbox(
            slide, x=0.55, y=1.9, w=12.2, h=4.6, text=slide_spec["message"],
            font=pptx_tokens.font_major(tokens), size_pt=pptx_tokens.role_pt(tokens, "appendix_body_pt"),
            color=pptx_tokens.color(tokens, "body_text"),
        )
        pptx_objects.add_page_number(slide, tokens, index, total)
    elif kind == "disclaimer":
        pptx_objects.add_nav_band(slide, tokens, "Important information", spec["title"])
        pptx_objects.add_disclaimer(slide, tokens, slide_spec["message"])
        pptx_objects.add_page_number(slide, tokens, index, total)
    pptx_objects.write_notes(slide, tokens, notes_text, traces)
    return slide


def _deck_gate_report(spec: Mapping, slides: Sequence) -> list[str]:
    issues = []
    if spec["slides"][-1]["kind"] != "disclaimer":
        issues.append("deck-argument: last slide is not the disclaimer")
    notes = {note["slide_index"]: note.get("text", "") for note in spec.get("speaker_notes") or []}
    note_traces = {note["slide_index"]: note.get("trace_refs") or [] for note in spec.get("speaker_notes") or []}
    rendered = {slide["index"]: slide for slide in slides or []}
    for slide in spec["slides"]:
        if len(slide["title"].split()) > 20 and slide["kind"] == "content":
            issues.append(f"deck-argument: slide {slide['slide_index']} action title exceeds 20 words")
        if slide["kind"] == "content":
            index = slide["slide_index"]
            if pptx_check.is_label_title(slide["title"]):
                issues.append(f"deck-argument: slide {index} uses a label title: {slide['title']}")
            if not str(notes.get(index, "")).strip():
                issues.append(f"deck-argument: slide {index} has no speaker notes")
            traces = list(dict.fromkeys(list(slide.get("trace_refs") or []) + list(note_traces.get(index) or [])))
            if not traces:
                issues.append(f"traceability: slide {index} has no trace_refs")
            rendered_slide = rendered.get(index)
            if rendered_slide is not None:
                exhibits = (
                    rendered_slide.get("tables", 0)
                    + rendered_slide.get("charts", 0)
                    + int(rendered_slide.get("blocks", 0))
                )
            else:
                exhibits = (
                    len(slide.get("table_ids") or [])
                    + len(slide.get("chart_ids") or [])
                    + (1 if _block_exhibit(slide) else 0)
                )
            if exhibits and len(traces) < exhibits:
                issues.append(
                    f"traceability: slide {index} has {exhibits} exhibits but {len(traces)} trace refs; one trace per exhibit is required"
                )
            if not slide.get("source_footer"):
                issues.append(f"source: slide {index} has no source footer")
    return issues


def build_deck(
    *,
    spec_path: str | Path,
    out_path: str | Path,
    template_ref: str | None = None,
    model_path: str | Path | None = None,
    workspace: Path | None = None,
    render: bool = True,
    overwrite: bool = False,
) -> dict:
    spec_path = Path(spec_path)
    out_path = Path(out_path)
    if out_path.exists() and not overwrite:
        raise UsageError(f"refusing to overwrite an existing artifact: {out_path.name}")
    spec = load_spec(spec_path)
    warnings: list[str] = []
    tokens = pptx_tokens.load_tokens(mode=spec.get("theme_mode", "default"))
    if spec.get("theme_mode") == "firm-brand":
        warnings.append("theme_mode: firm-brand; token source: templates/design-tokens.firm.json")
    if tokens["version"] != spec["design_token_version"]:
        raise GateError(
            f"token version mismatch: deck declares {spec['design_token_version']}, tokens are {tokens['version']}"
        )
    template_entry = _resolve_template(spec, template_ref, warnings, workspace)
    cached_values = model_values.load_values(model_path) if model_path is not None else {}
    template_path = kit_root() / template_entry.path
    if not template_path.is_file():
        raise GateError(f"template file missing: {template_entry.path}")
    template_profile = template_ingest.ingest_pptx(template_path)
    presentation = Presentation(str(template_path))
    theme = pptx_theme.apply_theme(presentation, tokens)
    layouts = pptx_theme.layout_map(presentation)
    if len(spec["slide_layouts"]) < 5:
        raise GateError("deck spec must declare at least five slide layouts")
    for slide_spec in sorted(spec["slides"], key=lambda slide: slide["slide_index"]):
        key = KIND_LAYOUT.get(slide_spec["kind"], "content")
        if slide_spec.get("layout_name") in spec["slide_layouts"]:
            key = slide_spec["layout_name"]
        layout = layouts.get(key) or layouts.get("content")
        _build_slide(
            presentation,
            layout,
            spec,
            slide_spec,
            tokens,
            model_path,
            warnings,
            cached_values,
            fill_placeholders=template_entry.vertical == "firm",
            image_root=spec_path.parent,
        )

    properties = presentation.core_properties
    properties.title = str(spec.get("title") or "")
    properties.author = str(spec.get("author") or "Agentii")
    properties.subject = f"{spec.get('deck_type')} deck ({spec.get('spec_version')})"
    properties.comments = "Generated by the Agentii Office kernel."
    run_dir = quarantine_dir() / f"pptx-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True)
    temp_path = run_dir / out_path.name
    presentation.save(temp_path)

    structure = pptx_check.structural_report(temp_path)
    slide_texts = pptx_check.slide_texts(Presentation(temp_path))
    argument = _deck_gate_report(spec, slide_texts)
    numbers = pptx_check.number_issues(slide_texts)
    language = pptx_check.language_issues(slide_texts)
    dates = pptx_check.date_issues(slide_texts, spec.get("as_of_date"))
    deck_presentation = Presentation(temp_path)
    design = (
        pptx_check.design_issues(deck_presentation, tokens)
        + pptx_check.zone_issues(deck_presentation, spec["title"])
        + pptx_check.narrative_issues(slide_texts)
        + pptx_check.contrast_issues(deck_presentation)
        + pptx_check.typography_issues(deck_presentation)
        + pptx_check.date_format_issues(slide_texts)
        + pptx_check.overflow_issues(deck_presentation)
        + pptx_check.overlap_issues(deck_presentation)
    )
    from . import review

    traces = list(pptx_check.trace_issues(slide_texts))
    traces += review.binding_issues(spec, model_path, deck_path=temp_path)
    trace_resolution = review.trace_report(temp_path, model_path, spec=spec)
    traces = list(traces) + list(trace_resolution["issues"])
    footers = pptx_check.footer_issues(slide_texts)
    visual = {"status": "not_run", "issues": ["visual-render: not rendered"]}
    render_result = None
    if render:
        render_dir = run_dir / "render"
        render_result = render_artifact(temp_path, format="png", out_dir=render_dir)
        visual = pptx_check.visual_report(render_result, len(slide_texts))

    is_pitch = spec.get("deck_type") == "pitch-deck"
    legacy_pitch = is_pitch and str(spec.get("spec_version")) == "2.0"
    if legacy_pitch:
        warnings.append(
            "pitch-deck spec_version 2.0 is legacy; regenerate as 2.2 to enforce the archetype grammar"
        )
    pitch_issues: list[str] = []
    pitch_rubric_report: dict = {}
    if is_pitch:
        pitch_rubric_report = pitch_argument.pitch_rubric_report(spec)
        if not legacy_pitch:
            pitch_issues = list(pitch_argument.pitch_skeleton_report(spec).issues)
            pitch_issues.extend(pitch_argument.pitch_argument_issues(spec))

    gate_sequence = ["structure", "deck-argument"]
    if is_pitch:
        gate_sequence += ["pitch-skeleton", "pitch-argument"]
    gate_sequence += [
        "source",
        "template",
        "design-conformance",
        "visual-render",
        "number-consistency",
        "language",
        "date",
        "traceability",
    ]
    if is_pitch:
        gate_sequence.append("pitch-rubric")
    gate_sequence.append("office-compat")

    template_gate = og.gate_template(template_entry.to_dict(), None)
    evaluators = {
        "structure": lambda: GateResult("structure", "pass" if structure["ok"] else "fail", structure["issues"], {}),
        "deck-argument": lambda: GateResult("deck-argument", "pass" if not argument else "fail", argument, {}),
        "source": lambda: GateResult("source", "pass" if not footers else "fail", footers, {}),
        "template": lambda: template_gate,
        "design-conformance": lambda: GateResult("design-conformance", "pass" if not design else "fail", design, {}),
        "visual-render": lambda: GateResult(
            "visual-render",
            "pass" if visual.get("status") == "rendered" and not visual.get("issues") else "fail",
            visual.get("issues") or ([] if visual.get("status") == "rendered" else ["visual-render: not rendered"]),
            {},
        ),
        "number-consistency": lambda: GateResult("number-consistency", "pass" if not numbers else "fail", numbers, {}),
        "language": lambda: GateResult("language", "pass" if not language else "fail", language, {}),
        "date": lambda: GateResult("date", "pass" if not dates else "fail", dates, {}),
        "traceability": lambda: GateResult(
            "traceability",
            "pass" if not traces else "fail",
            traces,
            {"resolved": (trace_resolution or {}).get("resolved", 0)},
        ),
        "office-compat": lambda: og.gate_office_compat(temp_path, "pptx"),
    }
    if is_pitch and legacy_pitch:
        legacy_finding = [
            "pitch gate not_run: spec_version 2.0 is legacy; regenerate as 2.2 to enforce the grammar"
        ]
        evaluators["pitch-skeleton"] = lambda: GateResult("pitch-skeleton", "not_run", legacy_finding, {"legacy": True})
        evaluators["pitch-argument"] = lambda: GateResult("pitch-argument", "not_run", legacy_finding, {"legacy": True})
        evaluators["pitch-rubric"] = lambda: GateResult("pitch-rubric", "not_run", legacy_finding, {"legacy": True})
    elif is_pitch:
        evaluators["pitch-skeleton"] = lambda: og.gate_pitch_skeleton(spec)
        evaluators["pitch-argument"] = lambda: og.gate_pitch_argument(spec)
        evaluators["pitch-rubric"] = lambda: og.gate_pitch_rubric(spec)
    runner = GateRunner(tuple(gate_sequence))
    runner.run_sequence(evaluators)
    blocking = runner.blocking_failure()
    if blocking is not None:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise GateError(f"blocking gate {blocking.id} failed: " + "; ".join(blocking.findings))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(temp_path), str(out_path))
    if render_result and render_result.get("ok"):
        render_result = persist_render(run_dir / "render", out_path, render_result)

    profile_path = kit_root() / "plugins" / "vertical-plugins" / "office-profiles" / f"{template_entry.vertical}.yaml"
    profile = {"id": template_entry.vertical, "version": "1.0.0"}
    if profile_path.is_file():
        try:
            profile_doc = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            profile_doc = {}
        profile["id"] = profile_doc.get("id", template_entry.vertical)
        profile["version"] = profile_doc.get("profile_version", "1.0.0")
    source_hashes = [mf.sha256_file(spec_path)]
    if profile_path.is_file():
        source_hashes.append(mf.sha256_file(profile_path))
    if model_path is not None:
        source_hashes.append(mf.sha256_file(model_path))
    manifest = mf.new_manifest(
        artifact_path=out_path,
        artifact_type="pptx",
        spec_version=spec["spec_version"],
        spec_hash=mf.sha256_file(spec_path),
        deck_type=spec["deck_type"],
        template={"id": template_entry.id, "version": template_entry.version,
                  "profile_version": "1.0.0",
                  "source_hash": mf.sha256_file(template_path),
                  "profile_hash": mf.sha256_json(template_profile),
                  "ingested": True},
        tokens={"version": tokens["version"], "hash": mf.sha256_file(pptx_tokens.token_path(spec.get("theme_mode", "default")))},
        profile=profile,
        source_hashes=source_hashes,
        as_of_date=spec.get("as_of_date") or "2026-06-30",
        as_of_cutoff=spec.get("as_of_cutoff"),
        deck_hash=mf.sha256_file(out_path),
        model_hash=mf.sha256_file(model_path) if model_path is not None else None,
        gates=runner.to_manifest(),
        warnings=warnings,
        render={"status": "rendered" if render_result and render_result.get("ok") else "not_run",
                "pdf": render_result.get("pdf") if render_result else None,
                "pngs": render_result.get("pngs") if render_result else []},
        qc={"status": "passed" if not numbers and not design and not language and not dates and not pitch_rubric_report.get("warnings") else "warnings",
            "findings_summary": {"critical": len(argument) + len(pitch_issues) + len(traces), "important": len(numbers) + len(design) + len(language) + len(dates), "minor": len(footers) + len(pitch_rubric_report.get("warnings") or [])}},
        pitch_rubric=pitch_rubric_report or None,
    )
    payload_issues = mf.manifest_payload_issues(manifest)
    if payload_issues:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise GateError("manifest: " + "; ".join(payload_issues))
    mf.record_gate(manifest, "manifest", "pass", [])
    token_source = pptx_tokens.token_path(spec.get("theme_mode", "default"))
    source_files = {"spec": spec_path, "template": template_path, "tokens": token_source, "profile": profile_path}
    if model_path:
        source_files["model"] = model_path
    mf.write_manifest(out_path, manifest, source_files=source_files)
    from .pptx_refresh import write_bindings

    write_bindings(out_path, spec, model_path)
    summary_path = _write_summary(out_path, spec, manifest, theme)
    shutil.rmtree(run_dir, ignore_errors=True)
    return {
        "ok": True,
        "artifact": str(out_path),
        "manifest": str(mf.manifest_path(out_path)),
        "summary_path": str(summary_path),
        "gates": {**runner.summary(), "manifest": "pass"},
        "theme": theme,
        "slides": len(spec["slides"]),
        "warnings": warnings,
    }


def _write_summary(out_path: Path, spec: Mapping, manifest: Mapping, theme: Mapping) -> Path:
    summary = out_path.with_name(spec.get("companion_summary", {}).get("path", out_path.stem + "-summary.md"))
    gates = ", ".join(f"{gate['id']}={gate['status']}" for gate in manifest.get("gates", []))
    warning_lines = [f"- {warning}" for warning in manifest.get("warnings") or []] or ["- none"]
    lines = [
        f"# {spec['title']} — deck summary",
        "",
        "## What was built",
        "",
        f"- {len(spec['slides'])} native slides ({spec['deck_type']}) on a 13.333 x 7.5 in canvas",
        f"- Template: {manifest['template']['id']}@{manifest['template']['version']}",
        f"- Tokens: {manifest['tokens']['version']}",
        f"- Policy: {theme.get('fonts', {})}",
        "",
        "## Checks run",
        "",
        gates,
        "",
    ]
    rubric = manifest.get("pitch_rubric")
    if rubric:
        dimensions = rubric.get("dimensions") or {}
        lines += [
            "## Pitch rubric",
            "",
            f"- Status: {rubric.get('status')} (floor {rubric.get('floor')})",
            *(
                f"- {name}: {value}"
                for name, value in dimensions.items()
                if value is not None
            ),
            *(
                f"- Warning: {warning}"
                for warning in rubric.get("warnings") or []
            ),
            "",
        ]
    lines += [
        "## Assumptions",
        "",
        "- Figures bind to the model or a citation; traces live in speaker notes.",
        "",
        "## Source coverage",
        "",
        *(f"- slide {slide['slide_index']}: {slide.get('source_footer', 'not supplied')}" for slide in spec["slides"] if slide["kind"] == "content"),
        "",
        "## Unresolved warnings",
        "",
        *warning_lines,
        "",
        "## File paths",
        "",
        f"- Deck: {out_path.name}",
        f"- Manifest: {mf.manifest_path(out_path).name}",
        "",
    ]
    summary.write_text("\n".join(lines), encoding="utf-8")
    return summary
