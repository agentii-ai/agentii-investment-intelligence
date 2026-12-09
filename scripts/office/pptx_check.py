"""Deck QC: structure, argument, numbers, design, render, traceability (FR-085–FR-092)."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Mapping, Sequence

from lxml import etree
from pptx import Presentation

import json

import jsonschema

from . import manifest as mf, pptx_tokens
from .paths import GateError, UsageError, contracts_dir, kit_root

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
        exhibit_texts = []
        tables = 0
        charts = 0
        pictures = 0
        block_exhibits: set[str] = set()
        for shape in slide.shapes:
            if str(shape.name or "").startswith("exhibit:"):
                block_exhibits.add(str(shape.name))
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.text.strip():
                            texts.append(run.text)
                if str(shape.name or "").startswith(("exhibit:", "block:")):
                    exhibit_texts.append(shape.text_frame.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                tables += 1
                for row in shape.table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            texts.append(cell.text)
                            exhibit_texts.append(cell.text)
            if getattr(shape, "has_chart", False) and shape.has_chart:
                charts += 1
                for plot in shape.chart.plots:
                    for series in plot.series:
                        for value in series.values:
                            if value is not None:
                                texts.append(_print_number(value))
                                exhibit_texts.append(_print_number(value))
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
                "exhibit_text": " ".join(exhibit_texts),
                "notes": notes,
                "tables": tables,
                "charts": charts,
                "pictures": pictures,
                "blocks": len(block_exhibits),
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


LABEL_TITLES = {
    "revenue", "margins", "risks", "execution", "valuation", "overview",
    "summary", "investment case", "appendix", "important information",
}


def is_label_title(title: str) -> bool:
    normalised = re.sub(r"[^a-z0-9 ]", "", str(title).lower()).strip()
    if normalised in LABEL_TITLES:
        return True
    words = normalised.split()
    return len(words) <= 2 and normalised not in {"key takeaways", "next steps"}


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


def _numeric_values(text: str) -> list[float]:
    values = []
    for match in NUMBER.finditer(text):
        value = float(match.group("number").replace(",", ""))
        suffix = match.group("suffix")
        values.append(value)
        if suffix in SCALES:
            values.append(value * SCALES[suffix])
        if suffix == "%":
            values.append(value / 100)
    return values


def narrative_issues(slides: Sequence[Mapping]) -> list[str]:
    """Flag a title number with no counterpart in the exhibit or notes."""
    issues = []
    for slide in slides:
        if not (slide["tables"] or slide["charts"] or slide.get("blocks", 0)):
            continue
        exhibit_text = " ".join([slide.get("exhibit_text", "")] + [slide["notes"]])
        exhibit_values = _numeric_values(exhibit_text)
        for match in NUMBER.finditer(slide["title"]):
            raw = match.group(0).strip()
            if not raw:
                continue
            value = float(match.group("number").replace(",", ""))
            suffix = match.group("suffix")
            if not match.group("currency") and not suffix and value < 1000:
                continue
            if not match.group("currency") and not suffix and 1900 <= value <= 2100:
                continue
            candidates = {value}
            if suffix in SCALES:
                candidates.add(value * SCALES[suffix])
            if suffix == "%":
                candidates.add(value / 100)
            matched = False
            if exhibit_values:
                matched = any(
                    abs(candidate - actual) <= max(1e-6, abs(candidate) * 1e-4)
                    for candidate in candidates
                    for actual in exhibit_values
                )
                if not matched and suffix == "%":
                    # A growth percentage can be implied by two level values.
                    for left in exhibit_values:
                        for right in exhibit_values:
                            if left and abs((right - left) / left * 100 - value) <= 0.5:
                                matched = True
                                break
                        if matched:
                            break
            if matched:
                continue
            issues.append(f"narrative: slide {slide['index']} title number {raw} is not in the exhibit or notes")
    return issues


def _relative_luminance(rgb: str) -> float:
    value = str(rgb).lstrip("#")
    if len(value) != 6:
        return 1.0
    channels = []
    for index in (0, 2, 4):
        channel = int(value[index:index + 2], 16) / 255
        channels.append(channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_issues(presentation) -> list[str]:
    """Flag same-colour text on a solid fill; absence of a fill is not judged."""
    issues = []
    for index, slide in enumerate(presentation.slides, start=1):
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False) or not shape.has_text_frame:
                continue
            try:
                if shape.fill.type is None or shape.fill.type != 1:
                    continue
                fill = str(shape.fill.fore_color.rgb)
            except (AttributeError, ValueError, TypeError):
                continue
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    if not run.text.strip():
                        continue
                    try:
                        text = str(run.font.color.rgb)
                    except (AttributeError, ValueError):
                        continue
                    if _relative_luminance(text) == _relative_luminance(fill):
                        issues.append(f"contrast: slide {index} text and fill are the same colour ({text})")
    return issues


def typography_issues(presentation) -> list[str]:
    issues = []
    for index, slide in enumerate(presentation.slides, start=1):
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False) or not shape.has_text_frame:
                continue
            for paragraph in shape.text_frame.paragraphs:
                sizes = {float(run.font.size.pt) for run in paragraph.runs if run.font.size}
                fonts = {run.font.name for run in paragraph.runs if run.font.name}
                if len(sizes) > 2 or len(fonts) > 1:
                    issues.append(f"typography: slide {index} paragraph mixes {len(fonts)} font(s) and {len(sizes)} size(s)")
    return issues


def date_format_issues(slides: Sequence[Mapping]) -> list[str]:
    patterns = [
        re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
        re.compile(r"\b\d{2}/\d{2}/\d{4}\b"),
        re.compile(r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4}\b", re.I),
        re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2}, \d{4}\b", re.I),
    ]
    formats = set()
    for slide in slides:
        for text in slide["texts"]:
            for pattern in patterns:
                for match in pattern.finditer(text):
                    formats.add(pattern.pattern)
                    if len(formats) > 1:
                        return [f"date-format: slide {slide['index']} uses more than one date format"]
    return []


PLACEHOLDER_SOURCES = {"", "not supplied", "n/a", "none", "tbd"}


def footer_issues(slides: Sequence[Mapping]) -> list[str]:
    issues = []
    for slide in slides:
        has_exhibit = (
            slide["tables"] or slide["charts"] or slide["pictures"]
            or slide.get("blocks", 0)
        )
        source = str(slide["footer"] or "").strip().lower()
        source = source.removeprefix("source:").strip()
        if has_exhibit and (source in PLACEHOLDER_SOURCES or "not supplied" in source):
            issues.append(f"source: slide {slide['index']} has an exhibit but no real source footer")
    return issues


def trace_issues(slides: Sequence[Mapping]) -> list[str]:
    issues = []
    for slide in slides:
        exhibits = slide["tables"] + slide["charts"] + slide["pictures"] + slide.get("blocks", 0)
        if not exhibits:
            continue
        notes = slide["notes"]
        if "Trace:" not in notes:
            issues.append(f"traceability: slide {slide['index']} has no trace in its speaker notes")
            continue
        block = notes.split("Trace:", 1)[1]
        if "not supplied" in block.lower():
            issues.append(f"traceability: slide {slide['index']} has a placeholder trace")
            continue
        refs = [line for line in block.splitlines() if line.strip().startswith("-")]
        if len(refs) < exhibits:
            issues.append(
                f"traceability: slide {slide['index']} has {exhibits} exhibit(s) but {len(refs)} trace(s)"
            )
    return issues


def argument_issues(
    slides: Sequence[Mapping],
    *,
    max_title_words: int = 20,
    content_indices: set[int] | None = None,
) -> list[str]:
    issues = []
    if not slides:
        return ["deck-argument: deck has no slides"]
    last_title = slides[-1]["title"].lower()
    last_text = " ".join(slides[-1]["texts"]).lower()
    if not any(marker in last_title or marker in last_text for marker in ("disclaimer", "important information")):
        issues.append("deck-argument: the last slide is not a disclaimer")
    for slide in slides:
        is_content = content_indices is None or slide["index"] in content_indices
        if not slide["title"]:
            issues.append(f"deck-argument: slide {slide['index']} has no title")
        if is_content and slide["title"] and len(slide["title"].split()) > max_title_words:
            issues.append(
                f"deck-argument: slide {slide['index']} action title exceeds {max_title_words} words"
            )
        has_exhibit = (
            slide["tables"] or slide["charts"] or slide["pictures"]
            or slide.get("blocks", 0)
        )
        if slide["index"] > 1 and is_content and not has_exhibit:
            if "disclaimer" not in slide["title"].lower():
                issues.append(f"deck-argument: slide {slide['index']} is bullets-only (no exhibit)")
        if not slide["notes"]:
            issues.append(f"deck-argument: slide {slide['index']} has no speaker notes")
        if slide["tables"] or slide["charts"]:
            if is_label_title(slide["title"]):
                issues.append(f"deck-argument: slide {slide['index']} uses a label title: {slide['title']}")
            if not slide["notes"].strip() or "not supplied" in slide["notes"].lower():
                issues.append(f"deck-argument: slide {slide['index']} has no usable speaker notes")
    return issues


# --------------------------------------------------------------------------
# Design and render


def deck_spec_for(path: str | Path) -> tuple[dict | None, str]:
    """Load and validate the authored deck spec recorded in the manifest.

    Returns (spec, error). The spec must parse, validate against the deck-spec
    schema and match the manifest's recorded hash; otherwise the caller fails
    the pitch gates closed.
    """
    try:
        sources = mf.read_sources(path)
        spec_path = Path(sources.get("spec", ""))
        if not spec_path.is_file():
            return None, "deck spec not found"
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        schema = json.loads((contracts_dir() / "deck-spec.schema.json").read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(schema).validate(spec)
        try:
            manifest = mf.load_manifest(path)
        except Exception:
            manifest = None
        recorded = ((manifest or {}).get("spec") or {}).get("hash")
        if recorded and recorded != mf.sha256_file(spec_path):
            return None, "deck spec hash does not match the manifest"
        return spec, ""
    except Exception as exc:
        return None, f"deck spec invalid: {exc}"


def deck_title_for(path: str | Path) -> str | None:
    try:
        sources = mf.read_sources(path)
        spec_path = Path(sources.get("spec", ""))
        if spec_path.is_file():
            return str(json.loads(spec_path.read_text(encoding="utf-8")).get("title") or "")
        candidate = kit_root() / spec_path
        if candidate.is_file():
            return str(json.loads(candidate.read_text(encoding="utf-8")).get("title") or "")
    except Exception:
        pass
    return None


def _all_text(slide) -> str:
    texts: list[str] = []
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            texts.append(shape.text_frame.text)
        if getattr(shape, "has_table", False) and shape.has_table:
            texts.extend(cell.text for row in shape.table.rows for cell in row.cells)
    return " ".join(texts)


def zone_issues(presentation, deck_title: str | None = None) -> list[str]:
    """Required zones on every slide after the cover (FR-075/FR-152)."""
    slides = list(presentation.slides)
    if not slides:
        return ["design-conformance: deck has no slides"]
    title = deck_title
    if not title and slides[0].shapes.title is not None:
        title = slides[0].shapes.title.text
    issues: list[str] = []
    for index, slide in enumerate(slides, start=1):
        if index == 1:
            continue
        text = _all_text(slide).lower()
        if title and title.lower() not in text:
            issues.append(f"design-conformance: slide {index} has no deck title in the nav band")
        if not re.search(r"\b\d+\s*/\s*\d+\b", text):
            issues.append(f"design-conformance: slide {index} has no page number")
        has_exhibit = any(
            getattr(shape, "has_table", False) or getattr(shape, "has_chart", False)
            or shape.shape_type == 13 or str(shape.name or "").startswith("exhibit:")
            for shape in slide.shapes
        )
        if has_exhibit and "source:" not in text:
            issues.append(f"design-conformance: slide {index} has an exhibit but no source zone")
    return issues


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
        try:
            if shape.fill is not None and shape.fill.type is not None:
                colors.append(str(shape.fill.fore_color.rgb))
        except (AttributeError, ValueError, TypeError):
            pass
        try:
            if shape.line is not None and shape.line.color is not None:
                colors.append(str(shape.line.color.rgb))
        except (AttributeError, ValueError, TypeError):
            pass
        if getattr(shape, "has_table", False) and shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    try:
                        if cell.fill is not None and cell.fill.type is not None:
                            colors.append(str(cell.fill.fore_color.rgb))
                    except (AttributeError, ValueError, TypeError):
                        pass
                    for paragraph in cell.text_frame.paragraphs:
                        for run in paragraph.runs:
                            if run.font.name:
                                fonts.append(run.font.name)
                            if run.font.size:
                                sizes.append(float(run.font.size.pt))
        if getattr(shape, "has_chart", False) and shape.has_chart:
            for plot in shape.chart.plots:
                for series in plot.series:
                    try:
                        if series.format.line.color.rgb is not None:
                            colors.append(str(series.format.line.color.rgb))
                    except (AttributeError, ValueError, TypeError):
                        pass
                    try:
                        if series.format.fill.type is not None:
                            colors.append(str(series.format.fill.fore_color.rgb))
                    except (AttributeError, ValueError, TypeError):
                        pass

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


BLOCKING_GATES = (
    "structure",
    "manifest",
    "deck-argument",
    "pitch-skeleton",
    "pitch-argument",
    "number-consistency",
    "design-conformance",
    "visual-render",
    "traceability",
    "source",
    "language",
    "date",
    "narrative",
    "contrast",
    "typography",
    "date-format",
)


def _aggregate(checks: Mapping[str, Mapping]) -> tuple[bool, list[str], dict[str, str]]:
    """Blocking gates fail delivery; advisory gates record a warning."""
    blocking: list[str] = []
    for gate in BLOCKING_GATES:
        report = checks.get(gate)
        if report is None:
            continue
        declared = report.get("status")
        if declared == "fail":
            blocking.extend(report.get("issues") or [])
        elif declared is None:
            if gate == "structure":
                if not report.get("ok"):
                    blocking.extend(report.get("issues") or [])
            elif report.get("issues"):
                blocking.extend(report["issues"])
    statuses: dict[str, str] = {}
    for gate, report in checks.items():
        declared = report.get("status")
        if declared in {"pass", "warn", "fail", "not_run"}:
            statuses[gate] = declared
            continue
        has_issues = bool(report.get("issues"))
        ok = report.get("ok", True)
        if not has_issues and ok:
            statuses[gate] = "pass"
        elif gate in BLOCKING_GATES:
            statuses[gate] = "fail"
        else:
            statuses[gate] = "warn"
    return not blocking, blocking, statuses


def check_deck(
    path: str | Path,
    render_dir: str | Path | None = None,
    as_of: str | None = None,
    tokens: Mapping | None = None,
    render_result: Mapping | None = None,
    reference_render_dir: str | Path | None = None,
    pitch: bool = False,
    model: str | Path | None = None,
) -> dict:
    path = Path(path)
    presentation = Presentation(path)
    slides = slide_texts(presentation)
    token_problem = ""
    if tokens is None:
        tokens, token_problem = token_source_for_deck(path)
    structure = structural_report(path)

    # visual-render is blocking and cannot be skipped: an unmade render fails closed.
    visual = {"status": "fail", "issues": ["visual-render: not rendered"]}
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
    try:
        verification = mf.verify_manifest(path)
    except Exception as exc:
        verification = {"errors": [f"manifest: {exc}"]}
    for stale in verification.get("stale") or []:
        manifest_issues.append(f"manifest: stale {stale}")
    for error in verification.get("errors") or []:
        manifest_issues.append(error if str(error).startswith("manifest") else f"manifest: {error}")
    for gate_id in verification.get("missing_gates") or []:
        manifest_issues.append(f"manifest: missing gate {gate_id}")
    for gate_id in verification.get("failed_gates") or []:
        manifest_issues.append(f"manifest: blocking gate {gate_id} failed")
    design = design_issues(presentation, tokens)
    zones = zone_issues(presentation, deck_title_for(path))
    overflow = overflow_issues(presentation) + overlap_issues(presentation)
    spec, spec_error = deck_spec_for(path)
    try:
        manifest = mf.load_manifest(path)
    except Exception:
        manifest = {}
    manifest_spec = manifest.get("spec") or {}
    manifest_pitch = manifest_spec.get("deck_type") == "pitch-deck"
    wants_pitch = pitch or manifest_pitch
    content_indices = (
        {
            slide["slide_index"]
            for slide in (spec or {}).get("slides") or []
            if slide.get("kind") == "content"
        }
        or None
    )
    trace_issues_full = list(trace_issues(slides))
    if spec is not None:
        from . import review

        trace_issues_full += review.trace_report(
            path, model, spec=spec, require_model_refs=model is not None
        )["issues"]
    checks = {
        "structure": structure,
        "manifest": {"issues": manifest_issues},
        "deck-argument": {
            "issues": argument_issues(
                slides,
                max_title_words=12 if wants_pitch else 20,
                content_indices=content_indices,
            )
        },
        "number-consistency": {"issues": numbers},
        "design-conformance": {"issues": design + zones + overflow},
        "visual-render": visual,
        "traceability": {"issues": trace_issues_full},
        "source": {"issues": footer_issues(slides)},
        "language": {"issues": language_issues(slides)},
        "date": {"issues": date_issues(slides, as_of)},
        "narrative": {"issues": narrative_issues(slides)},
        "contrast": {"issues": contrast_issues(presentation)},
        "typography": {"issues": typography_issues(presentation)},
        "date-format": {"issues": date_format_issues(slides)},
    }

    pitch_rubric: dict = {}
    if wants_pitch:
        from . import pitch_argument

        if spec is None:
            checks["pitch-skeleton"] = {
                "issues": [f"pitch-skeleton: {spec_error or 'deck spec not found'}"]
            }
            checks["pitch-argument"] = {
                "issues": ["pitch-argument: deck spec unavailable; cannot evaluate the pitch argument"]
            }
            pitch_rubric = {"status": "not_run", "reason": spec_error or "deck spec not found"}
        elif pitch and spec.get("deck_type") != "pitch-deck":
            checks["pitch-skeleton"] = {
                "issues": [f"pitch-skeleton: --pitch requested but deck_type is {spec.get('deck_type')}"]
            }
            checks["pitch-argument"] = {"issues": ["pitch-argument: not a pitch deck"]}
            pitch_rubric = {"status": "not_run", "reason": "not a pitch deck"}
        elif spec.get("deck_type") != "pitch-deck":
            checks["pitch-skeleton"] = {
                "issues": ["pitch-skeleton: manifest says pitch-deck but the spec does not"]
            }
            checks["pitch-argument"] = {
                "issues": ["pitch-argument: manifest/spec deck_type mismatch"]
            }
            pitch_rubric = {"status": "not_run", "reason": "deck_type mismatch"}
        elif str(spec.get("spec_version")) == "2.0":
            # Legacy-readable: the grammar is not enforced and is recorded not_run.
            finding = "pitch gate not_run: legacy spec_version 2.0; regenerate as 2.2"
            checks["pitch-skeleton"] = {"status": "not_run", "issues": [finding]}
            checks["pitch-argument"] = {"status": "not_run", "issues": [finding]}
            checks["pitch-rubric"] = {"status": "not_run", "issues": [finding]}
            pitch_rubric = {"status": "not_run", "legacy": True}
        else:
            skeleton = pitch_argument.pitch_skeleton_report(spec)
            checks["pitch-skeleton"] = {"issues": skeleton.issues}
            checks["pitch-argument"] = {"issues": pitch_argument.pitch_argument_issues(spec)}
            pitch_rubric = pitch_argument.pitch_rubric_report(spec)
            checks["pitch-rubric"] = {"issues": pitch_rubric["warnings"]}

    ok, blocking, gates = _aggregate(checks)
    return {
        "ok": ok,
        "gates": gates,
        "issues": blocking,
        "numbers": numbers,
        "design": design,
        "structural": structure,
        "slides": len(slides),
        "tables": sum(slide["tables"] for slide in slides),
        "charts": sum(slide["charts"] for slide in slides),
        "pitch_rubric": pitch_rubric,
    }
