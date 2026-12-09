"""Slide plan → native PPTX deck (FR-070–FR-080, FR-099)."""
from __future__ import annotations

import copy
import json
import zipfile
from pathlib import Path

import pytest
from pptx import Presentation

from office import manifest as mf, pptx_build, pptx_check
from office.paths import GateError, UsageError

pytestmark = pytest.mark.office

PLANS = Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans"
MODEL = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"


def _spec() -> dict:
    return json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))


def _write(tmp_path: Path, spec: dict) -> Path:
    path = tmp_path / "deck.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


@pytest.fixture
def deck(tmp_path):
    return pptx_build.build_deck(
        spec_path=PLANS / "pitch-12.json",
        out_path=tmp_path / "deck.pptx",
        model_path=MODEL,
    )


def test_pitch_10min_fixture_builds_with_pitch_gates(tmp_path):
    result = pptx_build.build_deck(
        spec_path=PLANS / "pitch-10min.json",
        out_path=tmp_path / "pitch10.pptx",
        model_path=MODEL,
    )
    manifest = mf.load_manifest(Path(result["artifact"]))
    gates = {gate["id"]: gate["status"] for gate in manifest["gates"]}
    assert result["slides"] == 14
    assert gates["pitch-skeleton"] == "pass"
    assert gates["pitch-argument"] == "pass"
    assert gates["pitch-rubric"] == "pass"


def test_pitch_build_fails_on_unbound_pillar(tmp_path):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    pillar = next(slide for slide in spec["slides"] if slide.get("archetype") == "pillar")
    pillar.pop("evidence_refs")
    with pytest.raises(GateError, match="pitch-argument"):
        pptx_build.build_deck(
            spec_path=_write(tmp_path, spec),
            out_path=tmp_path / "pitch10.pptx",
            model_path=MODEL,
        )


def test_builds_twelve_native_slides(deck):
    assert deck["ok"] is True
    assert deck["slides"] == 12
    path = Path(deck["artifact"])
    assert path.is_file()
    with zipfile.ZipFile(path) as archive:
        slides = [name for name in archive.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml")]
        charts = [name for name in archive.namelist() if name.startswith("ppt/charts/chart") and name.endswith(".xml")]
        assert len(slides) == 12
        assert len(charts) == 1
    presentation = Presentation(path)
    assert presentation.slide_width == 960 * 12700
    assert presentation.slide_height == 540 * 12700
    assert pre_slide_type(presentation, -1) == "disclaimer"


def pre_slide_type(presentation, index: int) -> str:
    title = presentation.slides[index].shapes.title.text.lower()
    return "disclaimer" if "important information" in title else title


def test_missing_model_trace_fails_the_build(tmp_path):
    spec = _spec()
    spec["slides"][3]["trace_refs"] = ["Missing!B2"]
    path = _write(tmp_path, spec)
    with pytest.raises(GateError, match="traceability"):
        pptx_build.build_deck(
            spec_path=path,
            out_path=tmp_path / "deck.pptx",
            model_path=MODEL,
        )
    assert not (tmp_path / "deck.pptx").exists()


def test_table_row_formats_override_column_formats(deck):
    presentation = Presentation(deck["artifact"])
    table = next(
        shape.table
        for slide in presentation.slides
        for shape in slide.shapes
        if getattr(shape, "has_table", False) and shape.has_table
    )
    rows = [[cell.text for cell in row.cells] for row in table.rows]
    assert rows[2][1] == "8.0%"
    assert rows[2][2] == "8.0%"


def test_no_text_shape_overlap(deck):
    issues = pptx_check.overlap_issues(Presentation(deck["artifact"]))
    assert issues == [], issues


def test_cover_renders_the_slide_message_as_the_lede(deck):
    presentation = Presentation(deck["artifact"])
    texts = [
        run.text
        for shape in presentation.slides[0].shapes
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame
        for paragraph in shape.text_frame.paragraphs
        for run in paragraph.runs
    ]
    assert "Editable IC deck built from the model" in texts


def test_native_table_and_chart(deck):
    presentation = Presentation(deck["artifact"])
    tables = sum(1 for slide in presentation.slides for shape in slide.shapes if getattr(shape, "has_table", False) and shape.has_table)
    charts = sum(1 for slide in presentation.slides for shape in slide.shapes if getattr(shape, "has_chart", False) and shape.has_chart)
    assert tables >= 4
    assert charts == 1


def test_notes_traces_are_deduplicated(deck):
    presentation = Presentation(deck["artifact"])
    for slide in presentation.slides:
        if not slide.has_notes_slide or "Trace:" not in slide.notes_slide.notes_text_frame.text:
            continue
        block = slide.notes_slide.notes_text_frame.text.split("Trace:", 1)[1]
        refs = [line.strip()[2:].strip() for line in block.splitlines() if line.strip().startswith("- ")]
        assert len(refs) == len(set(refs)), refs


def test_trace_lives_in_notes_not_on_canvas(deck):
    presentation = Presentation(deck["artifact"])
    traces = 0
    for slide in presentation.slides:
        notes = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
        if "Trace:" in notes:
            traces += 1
        canvas = " ".join(
            run.text
            for shape in slide.shapes
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame
            for paragraph in shape.text_frame.paragraphs
            for run in paragraph.runs
        )
        assert "Model!" not in canvas
        assert "Deck Data!" not in canvas
    assert traces >= 5


def test_source_footers_and_page_numbers(deck):
    presentation = Presentation(deck["artifact"])
    for slide in list(presentation.slides)[1:]:
        texts = [
            run.text
            for shape in slide.shapes
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame
            for paragraph in shape.text_frame.paragraphs
            for run in paragraph.runs
        ]
        joined = " ".join(texts)
        assert "/ 12" in joined


def test_manifest_and_summary(deck):
    path = Path(deck["artifact"])
    manifest = mf.load_manifest(path)
    assert manifest["artifact"]["type"] == "pptx"
    assert manifest["deck_hash"] == mf.sha256_file(path)
    statuses = {gate["id"]: gate["status"] for gate in manifest["gates"]}
    # pitch-12 is a v2.0 legacy pitch deck: the pitch gates are recorded not_run.
    assert all(status == "pass" for gate, status in statuses.items() if not gate.startswith("pitch-"))
    assert all(status == "not_run" for gate, status in statuses.items() if gate.startswith("pitch-"))
    assert mf.verify_manifest(path, model_path=MODEL)["ok"] is True
    summary = path.with_name("SMPL-pitch-summary.md")
    assert summary.is_file()
    assert "What was built" in summary.read_text(encoding="utf-8")


def test_structure_report_is_clean(deck):
    report = pptx_check.structural_report(deck["artifact"])
    assert report["ok"] is True, report["issues"]
    assert report["slides"] == 12
    assert report["tables"] == 4
    assert report["notes"] == 12


def test_final_slide_must_be_disclaimer(tmp_path):
    spec = _spec()
    spec["slides"][-1]["kind"] = "appendix"
    spec["slides"][-1]["exemption"] = "appendix"
    with pytest.raises(UsageError, match="disclaimer"):
        pptx_build.load_spec(_write(tmp_path, spec))


def test_content_slide_requires_trace(tmp_path):
    spec = _spec()
    content = next(slide for slide in spec["slides"] if slide["kind"] == "content")
    content["trace_refs"] = []
    with pytest.raises(UsageError, match="trace_refs"):
        pptx_build.load_spec(_write(tmp_path, spec))


def test_chart_without_model_is_refused(tmp_path):
    with pytest.raises(UsageError, match="requires a model"):
        pptx_build.build_deck(spec_path=PLANS / "pitch-12.json", out_path=tmp_path / "deck.pptx")


def test_unregistered_template_substitutes_house(tmp_path):
    spec = _spec()
    spec["template"] = {"id": "firm-unknown", "version": "1.0.0"}
    result = pptx_build.build_deck(
        spec_path=_write(tmp_path, spec), out_path=tmp_path / "deck.pptx", model_path=MODEL
    )
    assert any("substituted" in warning for warning in result["warnings"])


def test_token_version_mismatch_refused(tmp_path):
    spec = _spec()
    spec["design_token_version"] = "1.1.0"
    with pytest.raises(GateError, match="token version"):
        pptx_build.build_deck(spec_path=_write(tmp_path, spec), out_path=tmp_path / "d.pptx", model_path=MODEL)


def test_render_evidence_persists_beside_the_deck(deck):
    manifest = mf.load_manifest(Path(deck["artifact"]))
    pngs = manifest["render"]["pngs"]
    assert pngs
    assert all(Path(png).is_file() for png in pngs), pngs
    if manifest["render"].get("pdf"):
        assert Path(manifest["render"]["pdf"]).is_file()


def test_manifest_profile_is_the_template_vertical(deck):
    manifest = mf.load_manifest(Path(deck["artifact"]))
    assert manifest["profile"]["id"] == "models-and-pitches"
