"""Deck zones, title/nav, notes, label titles and fill conformance (T201)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches

from office import pptx_build, pptx_check
from office.paths import GateError

pytestmark = pytest.mark.office

PLANS = Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans"
MODEL = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"


@pytest.fixture
def deck(tmp_path):
    result = pptx_build.build_deck(spec_path=PLANS / "pitch-12.json", out_path=tmp_path / "deck.pptx", model_path=MODEL)
    return Path(result["artifact"])


def _spec(tmp_path) -> Path:
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def test_every_slide_after_cover_has_deck_title_and_page_number(deck):
    presentation = Presentation(deck)
    assert pptx_check.zone_issues(presentation, "Sample Co — Investment Case") == []
    slides = pptx_check.slide_texts(presentation)
    assert all("Sample Co — Investment Case" in " ".join(slide["texts"] + [slide["notes"]]) for slide in slides[1:])
    assert all(any("/" in text and text.strip().split("/")[0].strip().isdigit() for text in slide["texts"]) for slide in slides[1:])


def test_missing_nav_title_fails_zone_gate(deck):
    presentation = Presentation(deck)
    slide = presentation.slides[3]
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False) and "Sample Co" in shape.text_frame.text:
            shape.text_frame.text = "CASE"
    issues = pptx_check.zone_issues(presentation, "Sample Co — Investment Case")
    assert any("deck title" in issue for issue in issues)


def test_missing_speaker_notes_fails_build(tmp_path):
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    spec["speaker_notes"] = [note for note in spec["speaker_notes"] if note["slide_index"] != 4]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(GateError, match="speaker notes"):
        pptx_build.build_deck(spec_path=bad, out_path=tmp_path / "bad.pptx", model_path=MODEL)


def test_label_title_fails_build(tmp_path):
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    spec["slides"][3]["title"] = "Revenue"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(GateError, match="label title"):
        pptx_build.build_deck(spec_path=bad, out_path=tmp_path / "bad.pptx", model_path=MODEL)


def test_first_person_fails_build(tmp_path):
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    spec["slides"][3]["title"] = "We believe the company can win"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(GateError, match="language"):
        pptx_build.build_deck(spec_path=bad, out_path=tmp_path / "bad.pptx", model_path=MODEL)


def test_future_date_fails_build(tmp_path):
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    spec["as_of_date"] = "2026-06-30"
    spec["slides"][3]["message"] = "Revenue reaches 2028"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(GateError, match="date"):
        pptx_build.build_deck(spec_path=bad, out_path=tmp_path / "bad.pptx", model_path=MODEL)


def test_undeclared_shape_fill_fails_design_gate(deck):
    presentation = Presentation(deck)
    shape = presentation.slides[3].shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1), Inches(1), Inches(1), Inches(1))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(0xFF, 0x00, 0xFF)
    issues = pptx_check.design_issues(presentation, pptx_check.pptx_tokens.load_tokens())
    assert any("FF00FF" in issue for issue in issues)


def test_undeclared_chart_series_fill_fails_design_gate(deck):
    presentation = Presentation(deck)
    chart_shape = next(
        shape
        for slide in presentation.slides
        for shape in slide.shapes
        if getattr(shape, "has_chart", False) and shape.has_chart
    )
    series = chart_shape.chart.plots[0].series[0]
    series.format.fill.solid()
    series.format.fill.fore_color.rgb = RGBColor(0xFF, 0x00, 0xFF)

    issues = pptx_check.design_issues(presentation, pptx_check.pptx_tokens.load_tokens())
    assert any("FF00FF" in issue for issue in issues)


def test_placeholder_trace_fails_trace_gate(deck):
    presentation = Presentation(deck)
    notes = presentation.slides[3].notes_slide.notes_text_frame
    notes.text = "Talk track."
    issues = pptx_check.trace_issues(pptx_check.slide_texts(presentation))
    assert any("no trace" in issue for issue in issues)
    notes.text = "Talk track.\n\nTrace: not supplied"
    issues = pptx_check.trace_issues(pptx_check.slide_texts(presentation))
    assert any("placeholder trace" in issue for issue in issues)


def test_narrative_typography_contrast_and_date_format_checks(deck):
    presentation = Presentation(deck)
    slides = pptx_check.slide_texts(presentation)
    assert pptx_check.narrative_issues(slides) == []
    assert pptx_check.date_format_issues(slides) == []

    from pptx.util import Pt

    paragraph = presentation.slides[3].shapes.title.text_frame.paragraphs[0]
    first = paragraph.runs[0]
    first.font.name = "Georgia"
    first.font.size = Pt(18)
    second = paragraph.add_run()
    second.text = " mixed"
    second.font.name = "Courier New"
    second.font.size = Pt(18)
    assert pptx_check.typography_issues(presentation)

    shape = presentation.slides[3].shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1), Inches(1), Inches(2), Inches(0.5))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(0x1E, 0x2A, 0x4A)
    shape.text_frame.text = "invisible"
    for run in shape.text_frame.paragraphs[0].runs:
        run.font.color.rgb = RGBColor(0x1E, 0x2A, 0x4A)
    assert pptx_check.contrast_issues(presentation)

    mixed = [
        {"index": 1, "title": "T", "texts": ["2026-06-30"], "notes": "", "tables": 0, "charts": 0, "pictures": 0, "footer": ""},
        {"index": 2, "title": "T", "texts": ["06/30/2026"], "notes": "", "tables": 0, "charts": 0, "pictures": 0, "footer": ""},
    ]
    assert pptx_check.date_format_issues(mixed)


def test_refresh_scans_chart_axis_titles_and_derived_metrics(deck, tmp_path):
    from office import pptx_refresh

    presentation = Presentation(deck)
    for shape in presentation.slides[7].shapes:
        if getattr(shape, "has_chart", False) and shape.has_chart:
            shape.chart.value_axis.has_title = True
            shape.chart.value_axis.axis_title.text_frame.text = "Revenue $485M"
    box = presentation.slides[3].shapes.add_textbox(Inches(1), Inches(6), Inches(2), Inches(0.4))
    box.text_frame.text = "Growth 10%"
    presentation.save(deck)
    mapping = {
        "changes": [{"find": 485_000_000, "replace": 500_000_000}],
        "derived": [{"figure": "growth", "action": "recalculate", "find": 10, "replace": 12}],
    }
    planned = pptx_refresh.plan_refresh(deck, mapping)
    assert any(item["kind"] == "chart-axis" for item in planned)
    assert any(str(item["old"]).strip() == "10" for item in planned)
