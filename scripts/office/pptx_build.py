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

from . import KERNEL_VERSION, manifest as mf, model_values, office_gates as og, pptx_check, pptx_objects, pptx_theme, pptx_tokens, template_ingest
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
            if not slide.get("table_ids") and not slide.get("chart_ids"):
                raise UsageError(f"slide {slide['slide_index']} has no native exhibit")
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


def _build_slide(presentation, layout, spec: Mapping, slide_spec: Mapping, tokens: Mapping, model_path, warnings, cached_values, *, fill_placeholders: bool = False):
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
        pptx_objects.add_exhibit_label(slide, tokens, slide_spec["exhibit_ref"])
        added = 0
        for table_id in slide_spec.get("table_ids") or []:
            table_def = next(table for table in spec.get("tables") or [] if table["id"] == table_id)
            position = dict(table_def.get("position") or {})
            if added:
                position.setdefault("y", 5.4)
                position.setdefault("h", 1.5)
            pptx_objects.add_table(slide, {**table_def, "position": position}, tokens)
            added += 1
        for chart_id in slide_spec.get("chart_ids") or []:
            chart_def = next(chart for chart in spec.get("charts") or [] if chart["id"] == chart_id)
            data = pptx_objects.read_chart_data(chart_def, model_path, cached=cached_values)
            position = dict(chart_def.get("position") or {})
            if added:
                position.setdefault("y", 5.2)
                position.setdefault("h", 1.7)
            pptx_objects.add_chart(slide, {**chart_def, "position": position}, data, tokens)
            added += 1
        if not added:
            warnings.append(f"slide {index}: no native exhibit rendered")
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
    for slide in spec["slides"]:
        if len(slide["title"].split()) > 20 and slide["kind"] == "content":
            issues.append(f"deck-argument: slide {slide['slide_index']} action title exceeds 20 words")
        if slide["kind"] == "content":
            if pptx_check.is_label_title(slide["title"]):
                issues.append(f"deck-argument: slide {slide['slide_index']} uses a label title: {slide['title']}")
            if not str(notes.get(slide["slide_index"], "")).strip():
                issues.append(f"deck-argument: slide {slide['slide_index']} has no speaker notes")
            if not slide.get("trace_refs"):
                issues.append(f"traceability: slide {slide['slide_index']} has no trace_refs")
            if not slide.get("source_footer"):
                issues.append(f"source: slide {slide['slide_index']} has no source footer")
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
        )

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
    traces = pptx_check.trace_issues(slide_texts)
    trace_resolution = None
    if model_path is not None:
        from . import review

        trace_resolution = review.trace_report(temp_path, model_path)
        traces = list(traces) + list(trace_resolution["issues"])
    footers = pptx_check.footer_issues(slide_texts)
    visual = {"status": "not_run", "issues": ["visual-render: not rendered"]}
    render_result = None
    if render:
        render_dir = run_dir / "render"
        render_result = render_artifact(temp_path, format="png", out_dir=render_dir)
        visual = pptx_check.visual_report(render_result, len(slide_texts))

    runner = GateRunner(
        (
            "structure",
            "deck-argument",
            "source",
            "template",
            "design-conformance",
            "visual-render",
            "number-consistency",
            "language",
            "date",
            "traceability",
            "manifest",
            "office-compat",
        )
    )
    runner.run_sequence(
        {
            "structure": lambda: GateResult("structure", "pass" if structure["ok"] else "fail", structure["issues"], {}),
            "deck-argument": lambda: GateResult("deck-argument", "pass" if not argument else "fail", argument, {}),
            "source": lambda: GateResult("source", "pass" if not footers else "fail", footers, {}),
            "template": lambda: GateResult("template", "pass", [], {"id": template_entry.id}),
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
            "manifest": lambda: GateResult("manifest", "pass", [], {}),
            "office-compat": lambda: og.GateResult(
                "office-compat",
                "pass" if structure["ok"] else "fail",
                structure["issues"],
                {},
            ),
        }
    )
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
        qc={"status": "passed" if not numbers and not design and not language and not dates else "warnings",
            "findings_summary": {"critical": len(argument) + len(traces), "important": len(numbers) + len(design) + len(language) + len(dates), "minor": len(footers)}},
    )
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
        "gates": runner.summary(),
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
