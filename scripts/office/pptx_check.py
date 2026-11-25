"""Deck QC: structure, argument, numbers, design, render, traceability (FR-085–FR-092)."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Mapping, Sequence

from lxml import etree
from pptx import Presentation

from . import pptx_tokens
from .paths import GateError, UsageError

NUMBER = re.compile(
    r"(?P<currency>\$)?(?P<number>\d[\d,]*(?:\.\d+)?)\s*(?P<suffix>%|x|bn|billion|m|million|k|thousand|B|M|K)?"
)
SCALES = {"k": 1e3, "thousand": 1e3, "K": 1e3, "m": 1e6, "million": 1e6, "M": 1e6,
          "b": 1e9, "bn": 1e9, "billion": 1e9, "B": 1e9}
CONTENT_KINDS = {"content", "executive_summary", "appendix"}


# --------------------------------------------------------------------------
# Structure


def structural_report(path: str | Path) -> dict:
    path = Path(path)
    issues: list[str] = []
    if not path.is_file():
        raise UsageError(f"deck not found: {path}")
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return {"ok": False, "issues": ["not a valid OOXML package"], "slides": 0, "charts": 0, "tables": 0}
    with archive:
        if archive.testzip():
            issues.append(f"corrupt member: {archive.testzip()}")
        names = set(archive.namelist())
        for required in ("[Content_Types].xml", "ppt/presentation.xml"):
            if required not in names:
                issues.append(f"missing {required}")
        for name in sorted(names):
            if name.endswith(".rels"):
                try:
                    rels = etree.fromstring(archive.read(name))
                except etree.XMLSyntaxError:
                    issues.append(f"unparseable relationships: {name}")
                    continue
                base = _rels_base(name)
                for relation in rels:
                    if relation.get("TargetMode") == "External":
                        continue
                    target = relation.get("Target", "")
                    if target.startswith("/"):
                        resolved = target.lstrip("/")
                    else:
                        resolved = str((base / target)).replace("\\", "/")
                    # Normalise ../ segments.
                    parts = []
                    for part in resolved.split("/"):
                        if part == "..":
                            if parts:
                                parts.pop()
                        elif part and part != ".":
                            parts.append(part)
                    resolved = "/".join(parts)
                    if resolved not in names and not resolved.startswith("http"):
                        issues.append(f"relationship target missing: {name} -> {target}")
        slides = sorted(name for name in names if re.match(r"ppt/slides/slide\d+\.xml$", name))
        tables = 0
        drawingml = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        for slide in slides:
            try:
                root = etree.fromstring(archive.read(slide))
            except etree.XMLSyntaxError:
                issues.append(f"unparseable slide: {slide}")
                continue
            tables += len(root.findall(f".//{drawingml}tbl"))
        charts = sorted(name for name in names if re.match(r"ppt/charts/chart\d+\.xml$", name))
        for chart in charts:
            try:
                etree.fromstring(archive.read(chart))
            except etree.XMLSyntaxError:
                issues.append(f"unparseable chart: {chart}")
    return {
        "ok": not issues,
        "issues": issues,
        "slides": len(slides),
        "charts": len(charts),
        "tables": tables,
        "notes": len([name for name in names if re.match(r"ppt/notesSlides/notesSlide\d+\.xml$", name)]),
    }


def _rels_base(rels_name: str) -> Path:
    # ppt/slides/_rels/slide1.xml.rels -> ppt/slides
    path = Path(rels_name)
    return path.parent.parent


# --------------------------------------------------------------------------
# Text and numbers


def slide_texts(presentation) -> list[dict]:
    slides = []
    for index, slide in enumerate(presentation.slides, start=1):
        texts = []
        tables = 0
        charts = 0
        pictures = 0
        for shape in slide.shapes:
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.text.strip():
                            texts.append(run.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                tables += 1
                for row in shape.table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            texts.append(cell.text)
            if getattr(shape, "has_chart", False) and shape.has_chart:
                charts += 1
                for plot in shape.chart.plots:
                    for series in plot.series:
                        for value in series.values:
                            if value is not None:
                                texts.append(_print_number(value))
            if shape.shape_type == 13:  # picture
                pictures += 1
        notes = ""
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text
        title = slide.shapes.title.text if slide.shapes.title is not None else ""
        slides.append(
            {
                "index": index,
                "title": title,
                "texts": texts,
                "notes": notes,
                "tables": tables,
                "charts": charts,
                "pictures": pictures,
                "footer": next((text for text in texts if text.lower().startswith("source:")), ""),
            }
        )
    return slides


def _print_number(value: float) -> str:
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.2f}"


def number_issues(slides: Sequence[Mapping]) -> list[str]:
    """Detect the same quantity rendered in different scale/precision variants."""
    variants: dict[float, set[str]] = {}
    for slide in slides:
        for text in list(slide["texts"]) + ([slide["notes"]] if slide["notes"] else []):
            for match in NUMBER.finditer(text):
                raw = match.group(0).strip()
                number = float(match.group("number").replace(",", ""))
                suffix = match.group("suffix")
                currency = match.group("currency")
                if not currency and not suffix and abs(number) < 1000:
                    continue  # ordinals, page numbers and small counts
                if suffix == "%" and "%" in raw:
                    continue  # percentages are a different unit
                factor = SCALES.get(suffix, 1) if suffix else 1
                if suffix and suffix.lower() in {"x"}:
                    continue
                value = number * factor
                variants.setdefault(round(value, 4), set()).add(raw)
    issues = []
    for value, forms in sorted(variants.items()):
        if len(forms) > 1:
            normalised = {_normalise_form(form) for form in forms}
            if len(normalised) > 1:
                issues.append(
                    f"number-consistency: {value:,.0f} appears as {', '.join(sorted(forms))}"
                )
    return issues


def _normalise_form(form: str) -> str:
    return re.sub(r"[\s,$]", "", form).lower()


def language_issues(slides: Sequence[Mapping]) -> list[str]:
    issues = []
    for slide in slides:
        for text in slide["texts"]:
            lowered = text.lower()
            if re.search(r"\b(we|our|i|i'm|don't|can't|won't)\b", lowered):
                issues.append(f"language: slide {slide['index']} uses first person or a contraction: {text[:80]}")
    return issues


def date_issues(slides: Sequence[Mapping], as_of: str | None = None) -> list[str]:
    if not as_of:
        return []
    year = int(as_of[:4])
    issues = []
    for slide in slides:
        for text in slide["texts"]:
            for match in re.finditer(r"\b(20\d{2})\b", text):
                if int(match.group(1)) > year:
                    issues.append(f"date: slide {slide['index']} references {match.group(1)} after as-of {as_of}")
    return issues


def footer_issues(slides: Sequence[Mapping]) -> list[str]:
    issues = []
    for slide in slides:
        has_exhibit = slide["tables"] or slide["charts"] or slide["pictures"]
        if has_exhibit and slide["footer"] == "":
            issues.append(f"source: slide {slide['index']} has an exhibit but no source footer")
    return issues


def trace_issues(slides: Sequence[Mapping]) -> list[str]:
    issues = []
    for slide in slides:
        has_exhibit = slide["tables"] or slide["charts"] or slide["pictures"]
        if has_exhibit and "Trace:" not in slide["notes"]:
            issues.append(f"traceability: slide {slide['index']} has no trace in its speaker notes")
    return issues


def argument_issues(slides: Sequence[Mapping]) -> list[str]:
    issues = []
    if not slides:
        return ["deck-argument: deck has no slides"]
    last_title = slides[-1]["title"].lower()
    last_text = " ".join(slides[-1]["texts"]).lower()
    if not any(marker in last_title or marker in last_text for marker in ("disclaimer", "important information")):
        issues.append("deck-argument: the last slide is not a disclaimer")
    for slide in slides:
        if not slide["title"]:
            issues.append(f"deck-argument: slide {slide['index']} has no title")
        if slide["title"] and len(slide["title"].split()) > 20:
            issues.append(f"deck-argument: slide {slide['index']} action title exceeds 20 words")
        if slide["index"] > 1 and not slide["tables"] and not slide["charts"] and not slide["pictures"] and not slide["notes"]:
            if "disclaimer" not in slide["title"].lower():
                issues.append(f"deck-argument: slide {slide['index']} is bullets-only (no exhibit)")
        if not slide["notes"]:
            issues.append(f"deck-argument: slide {slide['index']} has no speaker notes")
    return issues


# --------------------------------------------------------------------------
# Design and render


def design_issues(presentation, tokens: Mapping) -> list[str]:
    fonts: list[str] = []
    colors: list[str] = []
    sizes: list[float] = []

    def scan(shape):
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    if not run.text.strip():
                        continue
                    if run.font.name:
                        fonts.append(run.font.name)
                    if run.font.size:
                        sizes.append(float(run.font.size.pt))
                    try:
                        if run.font.color and run.font.color.type is not None:
                            colors.append(str(run.font.color.rgb))
                    except (AttributeError, ValueError):
                        pass
        if getattr(shape, "has_table", False) and shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    for paragraph in cell.text_frame.paragraphs:
                        for run in paragraph.runs:
                            if run.font.name:
                                fonts.append(run.font.name)
                            if run.font.size:
                                sizes.append(float(run.font.size.pt))

    for slide in presentation.slides:
        for shape in slide.shapes:
            scan(shape)
    return pptx_tokens.validate_usage(tokens, fonts=fonts, colors=colors, sizes=sizes)


def overflow_issues(presentation) -> list[str]:
    width = presentation.slide_width
    height = presentation.slide_height
    issues = []
    for index, slide in enumerate(presentation.slides, start=1):
        for shape in slide.shapes:
            if shape.left is None or shape.top is None:
                continue
            if shape.left < 0 or shape.top < 0 or shape.left + shape.width > width + 1000 or shape.top + shape.height > height + 1000:
                issues.append(f"visual-render: slide {index} shape '{shape.name}' overflows the canvas")
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.font.size and run.font.size.pt < 6:
                            issues.append(f"visual-render: slide {index} text below 6pt")
    return issues


def overlap_issues(presentation) -> list[str]:
    """Flag text-bearing shapes whose boxes overlap materially (FR-086, SC-012)."""
    issues: list[str] = []
    for index, slide in enumerate(presentation.slides, start=1):
        boxes = []
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False) or not shape.has_text_frame:
                continue
            if not shape.text_frame.text.strip():
                continue
            if shape.left is None or shape.top is None or shape.width is None or shape.height is None:
                continue
            boxes.append((shape.name, shape.left, shape.top, shape.width, shape.height))
        for first in range(len(boxes)):
            name_a, ax, ay, aw, ah = boxes[first]
            for second in range(first + 1, len(boxes)):
                name_b, bx, by, bw, bh = boxes[second]
                overlap_width = max(0, min(ax + aw, bx + bw) - max(ax, bx))
                overlap_height = max(0, min(ay + ah, by + bh) - max(ay, by))
                if not overlap_width or not overlap_height:
                    continue
                # Placeholder boxes include generous padding; only a material
                # vertical collision with wide horizontal overlap is a defect.
                if overlap_height < 320_040 or overlap_width < 0.5 * min(aw, bw):
                    continue
                overlap = overlap_width * overlap_height
                smaller = min(aw * ah, bw * bh)
                if smaller and overlap / smaller > 0.25:
                    issues.append(
                        f"visual-render: slide {index} text shapes '{name_a}' and '{name_b}' overlap"
                    )
    return issues


def visual_report(render_result: Mapping | None, expected_slides: int) -> dict:
    if not render_result:
        return {"status": "not_run", "issues": ["visual-render: deck was not rendered"]}
    if render_result.get("status") != "rendered":
        return {"status": "failed", "issues": [f"visual-render: {render_result.get('reason', 'render failed')}"]}
    pngs = render_result.get("pngs") or []
    issues = []
    if len(pngs) != expected_slides:
        issues.append(f"visual-render: {len(pngs)} slides rendered for {expected_slides} slides")
    for png in pngs:
        if Path(png).stat().st_size < 2000:
            issues.append(f"visual-render: {Path(png).name} looks blank")
    return {"status": "rendered", "issues": issues, "slides": len(pngs)}


# --------------------------------------------------------------------------
# Check command


def token_source_for_deck(path: str | Path) -> tuple[dict, str]:
    """Return (tokens, problem). A missing/corrupt manifest is a QC finding, not a silent default."""
    from . import manifest as mf

    default = pptx_tokens.load_tokens()
    try:
        recorded = mf.load_manifest(Path(path))["tokens"]["hash"]
    except Exception as exc:
        return default, f"manifest missing or unreadable: {type(exc).__name__}"
    try:
        if mf.sha256_file(pptx_tokens.token_path("default")) == recorded:
            return default, ""
        firm = pptx_tokens.load_tokens(mode="firm-brand")
        if mf.sha256_file(pptx_tokens.token_path("firm-brand")) == recorded:
            return firm, ""
    except Exception as exc:
        return default, f"token set could not be resolved: {type(exc).__name__}"
    return default, "manifest token hash does not match any token set"


def tokens_for_deck(path: str | Path) -> dict:
    return token_source_for_deck(path)[0]


def check_deck(
    path: str | Path,
    render_dir: str | Path | None = None,
    as_of: str | None = None,
    tokens: Mapping | None = None,
    render_result: Mapping | None = None,
    reference_render_dir: str | Path | None = None,
) -> dict:
    path = Path(path)
    presentation = Presentation(path)
    slides = slide_texts(presentation)
    token_problem = ""
    if tokens is None:
        tokens, token_problem = token_source_for_deck(path)
    structure = structural_report(path)

    visual = {"status": "not_run", "issues": ["visual-render: not rendered"]}
    if render_result is not None:
        visual = visual_report(render_result, len(slides))
    elif render_dir:
        from .render import render_artifact

        visual = visual_report(render_artifact(path, format="png", out_dir=render_dir), len(slides))
        if reference_render_dir:
            from .render_similarity import compare_directories

            similarity = compare_directories(render_dir, reference_render_dir)
            visual["similarity"] = similarity
            visual["issues"] = list(visual.get("issues") or []) + list(similarity["issues"])

    numbers = number_issues(slides)
    manifest_issues = [f"manifest: {token_problem}"] if token_problem else []
    design = design_issues(presentation, tokens)
    overflow = overflow_issues(presentation) + overlap_issues(presentation)
    checks = {
        "structure": structure,
        "manifest": {"issues": manifest_issues},
        "deck-argument": {"issues": argument_issues(slides)},
        "number-consistency": {"issues": numbers},
        "design-conformance": {"issues": design + overflow},
        "visual-render": visual,
        "traceability": {"issues": trace_issues(slides)},
        "source": {"issues": footer_issues(slides)},
        "language": {"issues": language_issues(slides)},
        "date": {"issues": date_issues(slides, as_of)},
    }
    blocking = []
    for gate in ("structure", "manifest", "deck-argument", "number-consistency", "design-conformance", "visual-render", "traceability"):
        if gate == "structure":
            if not structure["ok"]:
                blocking.extend(structure["issues"])
        elif checks[gate]["issues"]:
            blocking.extend(checks[gate]["issues"])
    return {
        "ok": not blocking,
        "gates": {gate: ("pass" if not report.get("issues") and report.get("ok", True) else "fail") for gate, report in checks.items()},
        "issues": blocking,
        "numbers": numbers,
        "design": design,
        "structural": structure,
        "slides": len(slides),
        "tables": sum(slide["tables"] for slide in slides),
        "charts": sum(slide["charts"] for slide in slides),
    }
