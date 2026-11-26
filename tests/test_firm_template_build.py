"""Supplied deck templates are profiled and filled (T194)."""
from __future__ import annotations

from pathlib import Path

import pytest
from pptx import Presentation

from office import manifest as mf, pptx_build, template_ingest
from office.paths import UsageError

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
PLANS = KIT / "tests" / "fixtures" / "office" / "slide-plans"
MODEL = KIT / "tests" / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"
TEMPLATE = KIT / "templates" / "office" / "decks" / "house-research-deck.pptx"


def test_supplied_template_is_profiled_and_filled(tmp_path):
    profile = template_ingest.ingest_pptx(TEMPLATE)
    assert len(profile["layouts"]) >= 5
    result = pptx_build.build_deck(
        spec_path=PLANS / "pitch-12.json",
        out_path=tmp_path / "firm.pptx",
        model_path=MODEL,
        template_ref=str(TEMPLATE.relative_to(KIT)),
        workspace=KIT,
    )
    assert result["ok"] is True
    manifest = mf.load_manifest(Path(result["artifact"]))
    assert manifest["template"]["ingested"] is True
    assert manifest["template"]["profile_hash"].startswith("sha256:")
    assert manifest["template"]["id"].startswith("path-")

    presentation = Presentation(result["artifact"])
    content_slides = [slide for slide in presentation.slides if slide.shapes.title is not None]
    assert content_slides
    body_texts = []
    for slide in content_slides:
        for shape in slide.placeholders:
            if shape.placeholder_format.idx == 0:
                continue
            if hasattr(shape, "text_frame"):
                body_texts.append(shape.text_frame.text)
    assert any("Revenue rises from 500 to 540" in text for text in body_texts)


def test_supplied_template_outside_the_workspace_is_refused(tmp_path):
    stray = tmp_path / "stray.pptx"
    stray.write_bytes(TEMPLATE.read_bytes())

    with pytest.raises(UsageError, match="absolute paths are rejected"):
        pptx_build.build_deck(
            spec_path=PLANS / "pitch-12.json",
            out_path=tmp_path / "firm.pptx",
            model_path=MODEL,
            template_ref=str(stray),
            workspace=KIT,
        )

    with pytest.raises(UsageError, match="escapes"):
        pptx_build.build_deck(
            spec_path=PLANS / "pitch-12.json",
            out_path=tmp_path / "firm.pptx",
            model_path=MODEL,
            template_ref="../outside.pptx",
            workspace=KIT,
        )
