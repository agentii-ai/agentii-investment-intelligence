"""Generate the house PPTX templates from design tokens (FR-150, T194).

The house decks are not the python-pptx default 4:3 shell: every layout is
repositioned to the token canvas (16:9) so titles, nav bands and exhibits share
one geometry. Layout names are the logical names the deck kernel resolves.

Placeholder policy: house templates expose native title placeholders and a
canvas-sized body placeholder on the content layout. The kernel still draws its
own takeaway strip and exhibits because those are native shapes the analyst can
edit individually; a supplied firm template (`build-pptx --template`) opts into
placeholder filling instead.
"""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from . import pptx_theme, pptx_tokens
from .paths import kit_root

HOUSE_DECKS = (
    "house-research-deck",
    "house-pitch-deck",
    "house-ic-deck",
    "house-sector-deck",
    "house-valuation-deck",
)
HOUSE_LAYOUT_NAMES = {
    "title": "Title Slide",
    "content": "Title and Content",
    "section": "Section Header",
    "two-column": "Two Content",
    "comparison": "Comparison",
    "title-only": "Title Only",
    "blank": "Blank",
}
TITLE_BOX = (0.55, 0.45, 12.2, 0.85)
BODY_BOX = (0.55, 1.6, 12.2, 5.3)
COVER_TITLE_BOX = (0.55, 2.25, 12.2, 1.55)
COVER_SUBTITLE_BOX = (0.55, 4.0, 12.2, 1.0)
SECTION_TITLE_BOX = (0.6, 3.05, 11.9, 1.05)
SECTION_BODY_BOX = (0.6, 4.25, 11.9, 0.9)


def _place(shape, box: tuple[float, float, float, float]) -> None:
    left, top, width, height = box
    shape.left = Inches(left)
    shape.top = Inches(top)
    shape.width = Inches(width)
    shape.height = Inches(height)


def _placeholders(layout) -> list:
    return list(layout.placeholders)


def _apply_layout_geometry(presentation) -> None:
    for layout in presentation.slide_layouts:
        name = layout.name.strip().lower()
        for placeholder in _placeholders(layout):
            idx = placeholder.placeholder_format.idx
            if idx == 0:
                if name == "title slide":
                    _place(placeholder, COVER_TITLE_BOX)
                elif name == "section header":
                    _place(placeholder, SECTION_TITLE_BOX)
                else:
                    _place(placeholder, TITLE_BOX)
            elif idx == 1:
                if name == "title slide":
                    _place(placeholder, COVER_SUBTITLE_BOX)
                elif name == "section header":
                    _place(placeholder, SECTION_BODY_BOX)
                else:
                    _place(placeholder, BODY_BOX)

    master = presentation.slide_master
    for placeholder in master.placeholders:
        idx = placeholder.placeholder_format.idx
        if idx == 0:
            _place(placeholder, TITLE_BOX)
        elif idx == 1:
            _place(placeholder, BODY_BOX)


def _rename_layouts(presentation) -> None:
    layouts = list(presentation.slide_layouts)
    if len(layouts) < 6:
        raise RuntimeError("the python-pptx base template lost its layouts")
    for index, layout in enumerate(layouts):
        lowered = layout.name.strip().lower()
        if index == 0:
            layout.name = HOUSE_LAYOUT_NAMES["title"]
        elif index == 1:
            layout.name = HOUSE_LAYOUT_NAMES["content"]
        elif index == 2:
            layout.name = HOUSE_LAYOUT_NAMES["section"]
        elif lowered == "two content":
            layout.name = HOUSE_LAYOUT_NAMES["two-column"]
        elif lowered == "comparison":
            layout.name = HOUSE_LAYOUT_NAMES["comparison"]
        elif lowered == "title only":
            layout.name = HOUSE_LAYOUT_NAMES["title-only"]
        elif lowered == "blank":
            layout.name = HOUSE_LAYOUT_NAMES["blank"]


def pitch_template_description() -> str:
    """Expose the normative pitch sequence in the template metadata (FR-078/081)."""
    return (
        "Pitch-deck v2.1: title_thesis -> company_snapshot -> industry_context -> "
        "business_overview -> pillar x3-6 -> catalyst -> valuation/financials -> "
        "comparison -> risk_rebuttal -> returns_ask; 8-12 slides per ten minutes."
    )


def build_house_deck(path: str | Path, tokens: dict | None = None) -> Path:
    tokens = tokens or pptx_tokens.load_tokens()
    presentation = Presentation()
    pptx_theme.apply_theme(presentation, tokens)
    _rename_layouts(presentation)
    _apply_layout_geometry(presentation)
    if "pitch" in Path(path).stem:
        presentation.core_properties.title = "Agentii house pitch deck"
        presentation.core_properties.subject = pitch_template_description()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(str(path))
    return path


def build_house_decks(out_dir: str | Path | None = None) -> list[Path]:
    tokens = pptx_tokens.load_tokens()
    target = Path(out_dir) if out_dir else kit_root() / "templates" / "office" / "decks"
    written = [build_house_deck(target / f"{name}.pptx", tokens) for name in HOUSE_DECKS]
    if out_dir:
        legacy = target / "deck-house.pptx"
    else:
        legacy = kit_root() / "templates" / "office" / "deck-house.pptx"
    written.append(build_house_deck(legacy, tokens))
    return written


if __name__ == "__main__":
    for output in build_house_decks():
        print(output)
