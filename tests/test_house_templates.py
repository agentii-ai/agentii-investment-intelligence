"""House deck templates carry token canvas geometry and logical layouts (T194)."""
from __future__ import annotations

from pathlib import Path

import pytest
from pptx import Presentation

from office import pptx_templates, pptx_tokens

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
DECKS = KIT / "templates" / "office" / "decks"
LOGICAL_LAYOUTS = {"Title Slide", "Title and Content", "Section Header", "Title Only", "Blank"}


def _assert_house_geometry(path: Path) -> None:
    tokens = pptx_tokens.load_tokens()
    width, height = pptx_tokens.slide_size(tokens)
    presentation = Presentation(str(path))
    assert (presentation.slide_width, presentation.slide_height) == (width, height)

    names = {layout.name for layout in presentation.slide_layouts}
    assert LOGICAL_LAYOUTS <= names

    for layout in presentation.slide_layouts:
        for placeholder in layout.placeholders:
            if placeholder.placeholder_format.idx not in (0, 1):
                continue
            assert placeholder.left >= 0
            assert placeholder.top >= 0
            assert placeholder.left + placeholder.width <= width
            assert placeholder.top + placeholder.height <= height


@pytest.mark.parametrize("name", pptx_templates.HOUSE_DECKS)
def test_committed_house_templates_match_the_token_canvas(name):
    _assert_house_geometry(DECKS / f"{name}.pptx")


def test_house_templates_are_reproducible_from_tokens(tmp_path):
    written = pptx_templates.build_house_decks(tmp_path)
    assert len(written) == len(pptx_templates.HOUSE_DECKS) + 1
    for path in written:
        _assert_house_geometry(path)


def test_building_house_templates_does_not_touch_the_kit_tree(tmp_path):
    """An out_dir build is a test/build scratch operation; it must not rewrite a tracked template."""
    tracked = KIT / "templates" / "office" / "deck-house.pptx"
    before = tracked.read_bytes()
    written = pptx_templates.build_house_decks(tmp_path)
    assert tracked.read_bytes() == before
    assert (tmp_path / "deck-house.pptx") in written
