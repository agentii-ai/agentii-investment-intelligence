"""Deterministic PPTX theme generation from the shared tokens (FR-150–FR-157)."""
from __future__ import annotations

from typing import Mapping

from lxml import etree

from . import pptx_tokens

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
THEME_PART = "/ppt/theme/theme1.xml"


def theme_part(presentation):
    for part in presentation.part.package.iter_parts():
        if str(part.partname) == THEME_PART:
            return part
    return None


def apply_theme(presentation, tokens: Mapping) -> dict:
    """Apply colour slots, fonts and canvas size; deterministic for a token version."""
    width, height = pptx_tokens.slide_size(tokens)
    presentation.slide_width = width
    presentation.slide_height = height
    part = theme_part(presentation)
    if part is None:
        return {"theme": None, "colors": {}, "fonts": {}}
    root = etree.fromstring(part.blob)
    root.set("name", f"Agentii {tokens['version']}")
    colors = pptx_tokens.theme_colors(tokens)
    slot_map = {
        "dk1": "dk1", "lt1": "lt1", "dk2": "dk2", "lt2": "lt2",
        "accent1": "accent1", "accent2": "accent2", "hlink": "hyperlink", "folHlink": "followed_hyperlink",
    }
    scheme = root.find(f".//{{{A}}}clrScheme")
    if scheme is not None:
        for slot, token_key in slot_map.items():
            node = scheme.find(f"{{{A}}}{slot}")
            if node is None:
                node = etree.SubElement(scheme, f"{{{A}}}{slot}")
            for child in list(node):
                node.remove(child)
            srgb = etree.SubElement(node, f"{{{A}}}srgbClr")
            srgb.set("val", str(colors[token_key]).lstrip("#").upper())
        # Accent3-6 are derived from the chart palette so charts and text agree.
        palette = pptx_tokens.chart_palette(tokens)
        for index in range(3, 7):
            node = scheme.find(f"{{{A}}}accent{index}")
            if node is None:
                node = etree.SubElement(scheme, f"{{{A}}}accent{index}")
            for child in list(node):
                node.remove(child)
            srgb = etree.SubElement(node, f"{{{A}}}srgbClr")
            srgb.set("val", palette[index - 1].lstrip("#").upper())
    fonts = root.find(f".//{{{A}}}fontScheme")
    if fonts is not None:
        major = fonts.find(f"{{{A}}}majorFont")
        minor = fonts.find(f"{{{A}}}minorFont")
        if major is not None:
            latin = major.find(f"{{{A}}}latin")
            if latin is not None:
                latin.set("typeface", pptx_tokens.font_major(tokens))
        if minor is not None:
            latin = minor.find(f"{{{A}}}latin")
            if latin is not None:
                latin.set("typeface", pptx_tokens.font_minor(tokens))
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return {
        "theme": THEME_PART,
        "colors": colors,
        "fonts": {"major": pptx_tokens.font_major(tokens), "minor": pptx_tokens.font_minor(tokens)},
        "size": {"width": width, "height": height},
    }


def layout_map(presentation) -> dict[str, object]:
    """Map the deck's logical layout names to the template's layouts."""
    names = [layout.name for layout in presentation.slide_layouts]
    lowered = {name.lower(): layout for name, layout in zip(names, presentation.slide_layouts)}

    def pick(*candidates):
        for candidate in candidates:
            if candidate in lowered:
                return lowered[candidate]
        return presentation.slide_layouts[min(len(presentation.slide_layouts) - 1, candidates_index)]

    candidates_index = 1
    mapping = {}
    for key in ("title", "cover"):
        mapping[key] = pick("title slide", "title")
    for key in ("section", "divider"):
        mapping[key] = pick("section header", "section")
    for key in ("content", "two-column", "exhibit"):
        mapping[key] = pick("title and content", "title and content 2", "content")
    for key in ("executive-summary", "exec-summary"):
        mapping[key] = pick("title only", "title and content")
    for key in ("appendix", "disclaimer"):
        mapping[key] = pick("title only", "title and content", "blank")
    return mapping
