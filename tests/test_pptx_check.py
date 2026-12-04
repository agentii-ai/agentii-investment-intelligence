"""Deck QC: numbers, language, dates, sources, traces, overflow, render."""
from __future__ import annotations

from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches, Pt

from office import pptx_check, render

pytestmark = pytest.mark.office

DECKS = Path(__file__).resolve().parent / "fixtures" / "office" / "decks"


def _seed() -> Presentation:
    return Presentation(str(DECKS / "seed-variants.pptx"))


def test_number_variants_detected():
    issues = pptx_check.number_issues(pptx_check.slide_texts(_seed()))
    assert issues
    assert any("485" in issue for issue in issues)


def test_sc013_detects_ten_seeded_inconsistencies():
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    pairs = [
        ("$100M", "$0.1B"),
        ("$250M", "$250,000,000"),
        ("$480M", "$480.0 million"),
        ("$1.2B", "$1,200M"),
        ("$3.4B", "3.4 billion"),
        ("$15M", "$15,000K"),
        ("$42.5M", "$42,500K"),
        ("$750K", "$0.75M"),
        ("$2.5B", "2,500M"),
        ("$999M", "$0.999B"),
    ]
    for index, (first, second) in enumerate(pairs):
        box = slide.shapes.add_textbox(Inches(0.5), Inches(0.2 + index * 0.4), Inches(6), Inches(0.3))
        box.text_frame.text = f"{first} / {second}"
    issues = pptx_check.number_issues(pptx_check.slide_texts(presentation))
    assert len(issues) == 10, issues


def test_language_register():
    slides = [
        {"index": 1, "title": "T", "texts": ["We believe the company can win."], "notes": "", "tables": 0, "charts": 0, "pictures": 0, "footer": ""},
    ]
    issues = pptx_check.language_issues(slides)
    assert any("first person" in issue for issue in issues)


def test_date_drift():
    slides = [
        {"index": 1, "title": "T", "texts": ["Revenue reaches $600M in 2028."], "notes": "", "tables": 0, "charts": 0, "pictures": 0, "footer": ""},
    ]
    issues = pptx_check.date_issues(slides, "2026-06-30")
    assert any("2028" in issue for issue in issues)


def test_narrative_mismatch_is_detected():
    slides = [
        {
            "index": 4,
            "title": "Revenue reaches $540M",
            "texts": ["Revenue reaches $540M"],
            "notes": "Revenue reaches $500M.",
            "tables": 1,
            "charts": 0,
            "pictures": 0,
            "footer": "Source: 10-K",
        },
    ]
    issues = pptx_check.narrative_issues(slides)
    assert any("540" in issue for issue in issues)


def test_missing_footer_and_trace():
    slides = [
        {"index": 1, "title": "Revenue build", "texts": ["Revenue"], "notes": "", "tables": 1, "charts": 0, "pictures": 0, "footer": ""},
    ]
    assert pptx_check.footer_issues(slides)
    assert pptx_check.trace_issues(slides)


def test_argument_issues():
    slides = [
        {"index": 2, "title": "Revenue", "texts": [], "notes": "", "tables": 0, "charts": 0, "pictures": 0, "footer": ""},
    ]
    issues = pptx_check.argument_issues(slides)
    assert any("disclaimer" in issue for issue in issues)
    assert any("exhibit" in issue for issue in issues)


def test_overflow_detection(tmp_path):
    presentation = _seed()
    slide = presentation.slides[0]
    box = slide.shapes.add_textbox(Inches(13.2), Inches(7.3), Inches(2), Inches(1))
    box.text_frame.text = "overflow"
    issues = pptx_check.overflow_issues(presentation)
    assert any("overflows" in issue for issue in issues)


def test_visual_report_renders_every_slide(tmp_path):
    result = render.render_artifact(DECKS / "seed-variants.pptx", format="png", out_dir=tmp_path / "render")
    assert result["status"] == "rendered"
    report = pptx_check.visual_report(result, expected_slides=1)
    assert report["status"] == "rendered"
    assert report["slides"] == 1
    assert report["issues"] == []


def test_check_deck_requires_render(tmp_path):
    result = pptx_check.check_deck(DECKS / "seed-variants.pptx")
    assert result["ok"] is False
    assert result["gates"]["visual-render"] == "fail"


def test_check_deck_with_render(tmp_path):
    result = pptx_check.check_deck(DECKS / "seed-variants.pptx", render_dir=tmp_path / "render")
    assert result["gates"]["visual-render"] == "pass"
    # The seed deck intentionally carries number variants.
    assert result["gates"]["number-consistency"] == "fail"
    assert result["numbers"]


def test_us_is_not_first_person():
    slides = [
        {"index": 1, "title": "T", "texts": ["US market revenue and US$ pricing."], "notes": "", "tables": 1, "charts": 0, "pictures": 0, "footer": "Source: 10-K"},
    ]
    assert pptx_check.language_issues(slides) == []


@pytest.mark.parametrize("gate", ["source", "language", "date"])
def test_language_source_and_date_gates_block_delivery(gate):
    checks = {name: {"issues": []} for name in pptx_check.BLOCKING_GATES}
    checks["structure"] = {"ok": True, "issues": []}
    checks[gate] = {"issues": [f"{gate}: seeded"]}
    ok, blocking, statuses = pptx_check._aggregate(checks)
    assert ok is False
    assert f"{gate}: seeded" in blocking
    assert statuses[gate] == "fail"


def test_clean_gates_aggregate_to_ok():
    checks = {name: {"issues": []} for name in pptx_check.BLOCKING_GATES}
    checks["structure"] = {"ok": True, "issues": []}
    ok, blocking, statuses = pptx_check._aggregate(checks)
    assert ok is True
    assert blocking == []
    assert set(statuses) == set(pptx_check.BLOCKING_GATES)
    assert all(status == "pass" for status in statuses.values())
