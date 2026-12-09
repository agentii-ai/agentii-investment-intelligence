"""Regression tests for the 2026-12-07 deep analysis (Phase 17 remediation).

Every test targets a measured defect from the audit: pitch title length, rubric
completeness, the v2.2 pitch fields, archetype rendering, content-block exhibits,
gate honesty, named-range traceability and the value-bridge template.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
import openpyxl
import pytest
from pptx import Presentation

from office import manifest as mf, office_gates as og, pitch_argument, pptx_build, pptx_check, review

pytestmark = pytest.mark.office

FIX = Path(__file__).resolve().parent / "fixtures" / "office"
PLANS = FIX / "slide-plans"
MODEL = FIX / "workbooks" / "deck-model.xlsx"
VALUE_BRIDGE = FIX / "workbooks" / "value-bridge.json"
CONTRACTS = Path(__file__).resolve().parents[1] / "contracts"


def _content(index: int, archetype: str, **extra) -> dict:
    slide = {
        "slide_index": index,
        "kind": "content",
        "layout_name": "content",
        "title": f"{archetype} page",
        "message": f"{archetype} message",
        "section": "case",
        "archetype": archetype,
        "exhibit_ref": f"exhibit-{index}",
        "table_ids": ["t-generic"],
        "binding_refs": ["b-generic"],
        "source_footer": "Source: model",
        "trace_refs": ["Deck Data!B4"],
    }
    slide.update(extra)
    return slide


def _spec() -> dict:
    slides = [
        {"slide_index": 1, "kind": "cover", "layout_name": "title", "title": "Cover",
         "message": "Cover", "exemption": "cover"},
        _content(2, "title_thesis"),
        _content(3, "company_snapshot"),
        _content(4, "industry_context"),
        _content(5, "business_overview"),
        _content(6, "pillar", evidence_refs=["Source: model"]),
        _content(7, "pillar", evidence_refs=["Source: model"]),
        _content(8, "pillar", evidence_refs=["Source: model"]),
        _content(9, "catalyst", table_ids=["t-catalyst"], content_blocks=[
            {"type": "timeline", "observable_event": "NRC approval", "horizon": "medium"},
        ]),
        _content(10, "valuation"),
        _content(11, "risk_rebuttal", table_ids=["t-risk"]),
        _content(12, "returns_ask", table_ids=["t-ask"], ask={
            "target_price": 100.0, "upside_pct": 25.0, "horizon": "medium", "action": "buy",
        }),
        {"slide_index": 13, "kind": "disclaimer", "layout_name": "disclaimer",
         "title": "Important information", "message": "Important information", "exemption": "disclaimer"},
    ]
    return {
        "spec_version": "2.2",
        "deck_type": "pitch-deck",
        "title": "Pitch grammar fixture",
        "author": "Agentii",
        "template": {"id": "house-pitch-deck", "version": "1.0.1"},
        "theme_mode": "default",
        "design_token_version": "1.2.0",
        "slide_size": {"width_in": 13.333, "height_in": 7.5, "width_pt": 960,
                       "height_pt": 540, "scale": 1.333333},
        "slide_layouts": {name: {"master": "master"}
                          for name in ("title", "content", "section", "appendix", "disclaimer")},
        "sections": [{"id": "case", "conclusion": "The case is strong and fully evidenced."}],
        "slide_budget": {"minutes": 10, "min_slides": 8, "max_slides": 12},
        "slides": slides,
        "bindings": [{"id": "b-generic", "slide_index": 2, "object_id": "t-generic",
                       "target": {"kind": "cell", "workbook_path": "deck-model.xlsx",
                                  "sheet": "Deck Data", "ref": "B4"},
                       "expected_value": 540.0}],
        "source_footers": [],
        "speaker_notes": [],
        "tables": [
            {"id": "t-generic", "columns": ["Metric", "Value"], "rows": [["Revenue", 1.0]]},
            {"id": "t-catalyst", "columns": ["Event", "Horizon"], "rows": [["NRC approval", "medium"]]},
            {"id": "t-risk", "columns": ["Risk", "Rebuttal"],
             "rows": [["Input costs", "Pass-through clauses"], ["Concentration", "Contract extensions"]]},
            {"id": "t-ask", "columns": ["Target", "Upside"], "rows": [["100", "25%"]]},
        ],
    }


# ---------------------------------------------------------------------------
# Pitch title length (corpus blueprint: <= 12 words)


def _set_title(slide: dict, words: int) -> None:
    slide["title"] = " ".join(f"word{i}" for i in range(words))


def test_pitch_title_over_twelve_words_fails():
    spec = _spec()
    _set_title(spec["slides"][1], 13)
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert any("12 words" in issue for issue in issues), issues


def test_pitch_title_at_twelve_words_passes():
    spec = _spec()
    _set_title(spec["slides"][1], 12)
    issues = pitch_argument.pitch_skeleton_report(spec).issues
    assert not any("12 words" in issue for issue in issues), issues


# ---------------------------------------------------------------------------
# Rubric completeness and the optional falsification dimension


def test_partial_rubric_is_incomplete():
    spec = _spec()
    spec["pitch_rubric"] = {
        "thesis_clarity": 4.0,
        "evidence_quality": 4.0,
        "catalyst_specificity": 4.0,
        "floor": 3.0,
    }
    report = pitch_argument.pitch_rubric_report(spec)
    assert report["status"] == "incomplete"
    assert any("missing" in warning for warning in report["warnings"]), report


def test_full_rubric_is_scored_with_optional_falsification():
    spec = _spec()
    spec["pitch_rubric"] = {
        "thesis_clarity": 4.0,
        "evidence_quality": 4.0,
        "catalyst_specificity": 4.0,
        "valuation_rigor": 4.0,
        "risk_handling": 4.0,
        "falsification": 3.5,
        "floor": 3.0,
    }
    report = pitch_argument.pitch_rubric_report(spec)
    assert report["status"] == "scored"
    assert report["dimensions"]["falsification"] == 3.5


def test_pitch_contract_warnings_flag_consensus_and_valuation():
    spec = _spec()
    warnings = pitch_argument.pitch_contract_warnings(spec)
    assert any("consensus" in warning.lower() for warning in warnings), warnings
    assert any("valuation_method" in warning for warning in warnings), warnings
    assert any("assumptions" in warning for warning in warnings), warnings


def test_pitch_contract_warnings_clear_when_declared():
    spec = _spec()
    spec["slides"][1]["consensus_contrast"] = "Consensus prices a cyclical; the recurring mix is durable."
    spec["slides"][9]["valuation_method"] = "multiple"
    spec["slides"][9]["assumptions"] = "8x EBITDA on FY2026E; no multiple expansion."
    warnings = pitch_argument.pitch_contract_warnings(spec)
    assert not any("consensus" in warning.lower() for warning in warnings), warnings
    assert not any("valuation_method" in warning for warning in warnings), warnings


# ---------------------------------------------------------------------------
# deck-spec v2.2 additive fields


def _schema() -> dict:
    return json.loads((CONTRACTS / "deck-spec.schema.json").read_text(encoding="utf-8"))


def test_deck_schema_accepts_v22_fields():
    spec = _spec()
    spec["slides"][1]["consensus_contrast"] = "Consensus is wrong."
    spec["slides"][9]["valuation_method"] = "bridge"
    spec["slides"][9]["assumptions"] = "Run-rate contribution holds for twelve months."
    spec["slides"][9]["footnotes"] = ["1. Segment EBITDA is adjusted."]
    spec["slides"][8]["content_blocks"][0]["catalyst_type"] = "regulatory"
    spec["pitch_rubric"] = {"thesis_clarity": 4.0, "falsification": 4.0}
    jsonschema.Draft202012Validator(_schema()).validate(spec)


def test_deck_schema_rejects_unknown_catalyst_type():
    spec = _spec()
    spec["slides"][8]["content_blocks"][0]["catalyst_type"] = "rumour"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(_schema()).validate(spec)


def test_deck_schema_declares_v22():
    schema = _schema()
    assert "2.2" in schema["properties"]["spec_version"]["enum"]
    assert "falsification" in schema["properties"]["pitch_rubric"]["properties"]


def test_office_profile_declares_pitch_skeleton_and_budget():
    import yaml

    profile = yaml.safe_load(
        (Path(__file__).resolve().parents[1] / "plugins" / "vertical-plugins" / "office-profiles"
         / "models-and-pitches.yaml").read_text(encoding="utf-8")
    )
    deck_types = profile["output_profile"].get("deck_types") or {}
    assert "pitch-deck" in deck_types
    pitch = deck_types["pitch-deck"]
    assert pitch["skeleton"]
    assert pitch["budget"] == "0.8x-1.2x minutes; 8-12 per ten minutes"


def test_delta_contract_treats_valuation_and_financials_as_either_or():
    delta = CONTRACTS / "deck-spec-v2.1-delta.md"
    if not delta.is_file():
        delta = Path(__file__).resolve().parents[2] / "specs" / "073-financial-xlsx-pptx" / "contracts" / "deck-spec-v2.1-delta.md"
    text = delta.read_text(encoding="utf-8")
    assert "valuation** and **financials** share a slot" in text or "valuation/financials" in text
    assert "every other archetype is required" not in text


# ---------------------------------------------------------------------------
# Archetype rendering and block exhibits


@pytest.fixture
def pitch_deck(tmp_path):
    built = pptx_build.build_deck(
        spec_path=PLANS / "pitch-10min.json",
        out_path=tmp_path / "pitch10.pptx",
        model_path=MODEL,
    )
    return Path(built["artifact"])


def _slide_shapes(path: Path, index: int):
    return list(Presentation(path).slides[index].shapes)


def test_company_snapshot_renders_kpi_cards(pitch_deck):
    shapes = _slide_shapes(pitch_deck, 2)
    assert any(shape.name == "exhibit:kpi_cards" for shape in shapes)
    assert not any(getattr(shape, "has_table", False) and shape.has_table for shape in shapes)


def test_catalyst_renders_native_timeline(pitch_deck):
    shapes = _slide_shapes(pitch_deck, 8)
    assert any(shape.name == "exhibit:timeline" for shape in shapes)
    assert not any(getattr(shape, "has_table", False) and shape.has_table for shape in shapes)


def test_pillar_renders_bullet_cards(pitch_deck):
    shapes = _slide_shapes(pitch_deck, 5)
    assert any(shape.name in {"exhibit:bullet_cards", "block:bullet_cards"} for shape in shapes)
    texts = [
        run.text for shape in shapes
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame
        for paragraph in shape.text_frame.paragraphs for run in paragraph.runs
    ]
    assert any("Contracted backlog" in text for text in texts)


def test_returns_ask_renders_ask_strip(pitch_deck):
    shapes = _slide_shapes(pitch_deck, 11)
    assert any(shape.name == "block:ask" for shape in shapes)
    texts = [
        run.text for shape in shapes
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame
        for paragraph in shape.text_frame.paragraphs for run in paragraph.runs
    ]
    assert "$79" in texts and "53%" in texts


def test_title_thesis_renders_consensus_callout(pitch_deck):
    texts = [
        run.text for shape in _slide_shapes(pitch_deck, 1)
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame
        for paragraph in shape.text_frame.paragraphs for run in paragraph.runs
    ]
    assert any("Consensus prices SMPL" in text for text in texts)


def test_valuation_renders_method_and_assumptions(pitch_deck):
    shapes = _slide_shapes(pitch_deck, 9)
    texts = [
        run.text for shape in shapes
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame
        for paragraph in shape.text_frame.paragraphs for run in paragraph.runs
    ]
    assert any("Multiple valuation" in text for text in texts)
    assert any("8.0x FY2026E EBITDA" in text for text in texts)


def test_slide_texts_counts_block_exhibits(pitch_deck):
    slides = pptx_check.slide_texts(Presentation(pitch_deck))
    assert slides[2]["blocks"] == 1
    assert slides[8]["blocks"] == 1
    # The pillar's bullet cards support the table exhibit, so the table is the
    # one exhibit counted for the trace requirement.
    assert slides[5]["blocks"] == 0
    assert slides[5]["tables"] == 1


def test_content_blocks_only_slide_is_accepted(tmp_path):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    snapshot = next(slide for slide in spec["slides"] if slide.get("archetype") == "company_snapshot")
    snapshot["table_ids"] = []
    snapshot["content_blocks"] = [
        {"type": "kpi_cards", "title": "Revenue", "value": "500"},
        {"type": "kpi_cards", "title": "EBITDA", "value": "100"},
    ]
    path = tmp_path / "pitch.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    assert pptx_build.load_spec(path)["deck_type"] == "pitch-deck"


def test_bullets_only_slide_is_rejected(tmp_path):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    snapshot = next(slide for slide in spec["slides"] if slide.get("archetype") == "company_snapshot")
    snapshot["table_ids"] = []
    snapshot["content_blocks"] = [{"type": "bullets", "text": "only words"}]
    path = tmp_path / "pitch.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(Exception, match="no native exhibit"):
        pptx_build.load_spec(path)


def test_content_slide_requires_binding_refs(tmp_path):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    spec["slides"][1]["binding_refs"] = []
    path = tmp_path / "pitch.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(Exception, match="binding_refs"):
        pptx_build.load_spec(path)


def test_placeholder_source_footer_fails():
    slides = [{
        "index": 2, "title": "T", "texts": [], "notes": "", "tables": 1,
        "charts": 0, "pictures": 0, "blocks": 0, "footer": "Source: not supplied",
    }]
    assert any("no real source" in issue for issue in pptx_check.footer_issues(slides))


def test_bullets_only_slide_with_notes_still_fails_argument():
    slides = [{
        "index": 2, "title": "A real action title", "texts": ["words"], "notes": "Talk track",
        "tables": 0, "charts": 0, "pictures": 0, "blocks": 0, "footer": "Source: model",
    }]
    assert any("bullets-only" in issue for issue in pptx_check.argument_issues(slides))


# ---------------------------------------------------------------------------
# Traceability, gates and chart fidelity


def test_named_range_traceability_resolves():
    workbook = openpyxl.load_workbook(MODEL, data_only=True)
    try:
        assert review._model_ref_exists(workbook, "Deck Data", "revenue_fy2026")
        assert review._model_ref_exists(workbook, "Deck Data", "B4")
        assert not review._model_ref_exists(workbook, "Deck Data", "revenue_missing")
    finally:
        workbook.close()


def test_binding_expected_value_mismatch_fails_build(tmp_path):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    spec["bindings"][0]["expected_value"] = 999.0
    path = tmp_path / "pitch.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(Exception, match="traceability"):
        pptx_build.build_deck(spec_path=path, out_path=tmp_path / "pitch.pptx", model_path=MODEL)


def test_template_gate_fails_deprecated_template():
    result = og.gate_template({"id": "house-pitch-deck", "status": "deprecated", "tokens_version": "1.2.0"})
    assert result.status == "fail"


def test_manifest_payload_gate_catches_missing_gates():
    issues = mf.manifest_payload_issues({"artifact": {"type": "pptx"}, "gates": []})
    assert any("missing gate" in issue for issue in issues), issues


def test_office_compat_gate_rejects_garbage(tmp_path):
    path = tmp_path / "bad.pptx"
    path.write_text("not a zip", encoding="utf-8")
    assert og.gate_office_compat(path, "pptx").status == "fail"


def test_combo_chart_is_refused():
    from office import pptx_objects

    with pytest.raises(Exception, match="combo"):
        pptx_objects._chart_type("combo")


def test_waterfall_chart_is_native_stacked():
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from office import pptx_objects, pptx_tokens

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    data = CategoryChartData()
    data.categories = ["Current", "Run-rate", "New build"]
    data.add_series("Bridge", (100.0, 20.0, 15.0))
    tokens = pptx_tokens.load_tokens()
    chart = pptx_objects.add_chart(
        slide, {"id": "bridge", "chart_type": "waterfall", "native": True}, data, tokens
    )
    assert chart.chart_type == XL_CHART_TYPE.COLUMN_STACKED
    assert chart.series[1].format.fill.type is not None


def test_image_exception_inserts_a_picture(tmp_path):
    from PIL import Image
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from office import pptx_objects, pptx_tokens

    Image.new("RGB", (10, 10), "red").save(tmp_path / "exhibit.png")
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    shape = pptx_objects.add_chart(
        slide,
        {"id": "sankey", "chart_type": "bar", "native": False,
         "image_exception": "Sankey is not native", "image_path": "exhibit.png",
         "_image_root": str(tmp_path)},
        None, pptx_tokens.load_tokens(),
    )
    assert shape.shape_type == MSO_SHAPE_TYPE.PICTURE
    assert shape.name == "exhibit:image"


# ---------------------------------------------------------------------------
# Value-bridge template, chart and deck binding (SC-043)


def test_house_value_bridge_template_has_all_checks_and_a_chart():
    from openpyxl import load_workbook

    path = Path(__file__).resolve().parents[1] / "templates" / "office" / "models" / "house-value-bridge.xlsx"
    workbook = load_workbook(path, data_only=False)
    try:
        ids = [row[0] for row in workbook["Checks"].iter_rows(min_row=2, values_only=True) if row[0]]
        assert {"bridge-ties", "waterfall-ties", "upside-ties"} <= set(ids), ids
        assert sum(len(sheet._charts) for sheet in workbook.worksheets) >= 1
        assert workbook["Waterfall"]["B2"].value == 100
        assert workbook["Waterfall"]["B5"].value == 30
    finally:
        workbook.close()


def test_value_bridge_build_injects_the_core_waterfall_chart(tmp_path):
    from office import xlsx_build

    spec = json.loads(VALUE_BRIDGE.read_text(encoding="utf-8"))
    spec["charts"] = []
    path = tmp_path / "value-bridge.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    result = xlsx_build.build_workbook(spec_path=path, out_path=tmp_path / "bridge.xlsx")
    assert result["gates"]["chart"] == "pass"
    workbook = openpyxl.load_workbook(result["artifact"], data_only=False)
    try:
        assert sum(len(sheet._charts) for sheet in workbook.worksheets) >= 1
    finally:
        workbook.close()


def test_value_bridge_deck_bindings_trace_named_ranges(tmp_path):
    from office import pptx_refresh, xlsx_build

    workbook = Path(xlsx_build.build_workbook(
        spec_path=VALUE_BRIDGE, out_path=tmp_path / "bridge.xlsx"
    )["artifact"])
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    targets = {
        2: ("current_price", "Inputs!B2", 100.0),
        3: ("target_price", "Bridge!B6", 145.0),
        4: ("current_price", "Inputs!B2", 100.0),
        5: ("target_price", "Bridge!B6", 145.0),
        6: ("current_price", "Inputs!B2", 100.0),
        7: ("contribution_run_rate", "Bridge!B3", 15.0),
        8: ("contribution_announced", "Bridge!B4", 10.0),
        9: ("target_price", "Bridge!B6", 145.0),
        10: ("target_price", "Bridge!B6", 145.0),
        11: ("current_price", "Inputs!B2", 100.0),
        12: ("bridge_upside", "Bridge!B7", 0.45),
    }
    for binding in spec["bindings"]:
        name, ref, expected = targets[binding["slide_index"]]
        sheet = ref.split("!")[0]
        binding["target"] = {
            "kind": "named_range", "workbook_path": "bridge.xlsx",
            "name": name, "sheet": sheet, "ref": ref.split("!")[1],
        }
        binding["expected_value"] = expected
    for slide in spec["slides"]:
        if slide.get("kind") == "content":
            name, ref, _ = targets[slide["slide_index"]]
            slide["trace_refs"] = [ref]
    for note in spec.get("speaker_notes") or []:
        if note["slide_index"] in targets:
            note["trace_refs"] = [targets[note["slide_index"]][1]]
    path = tmp_path / "pitch.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    built = pptx_build.build_deck(
        spec_path=path, out_path=tmp_path / "pitch.pptx", model_path=workbook
    )
    assert built["gates"]["traceability"] == "pass"
    # A model change appears in the sync plan through the named-range binding.
    from openpyxl.workbook.defined_name import DefinedName

    workbook_obj = openpyxl.load_workbook(workbook)
    try:
        workbook_obj["Inputs"]["B7"] = 150
        # Point the named range at the literal so the changed value is readable
        # without a recalculation cache.
        workbook_obj.defined_names["target_price"] = DefinedName(
            "target_price", attr_text="Inputs!$B$7"
        )
        workbook_obj.save(workbook)
    finally:
        workbook_obj.close()
    plan = pptx_refresh.plan_sync(built["artifact"], workbook)
    assert any(item["binding"] == "b10" for item in plan["plan"]), plan


def test_table_block_ref_is_a_native_exhibit(tmp_path, pitch_deck):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    thesis = next(slide for slide in spec["slides"] if slide.get("archetype") == "title_thesis")
    thesis["table_ids"] = []
    thesis["content_blocks"] = [{"type": "table", "ref": "t-thesis"}]
    path = tmp_path / "pitch.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    built = pptx_build.build_deck(
        spec_path=path, out_path=tmp_path / "pitch.pptx", model_path=MODEL
    )
    shapes = _slide_shapes(Path(built["artifact"]), 1)
    assert any(getattr(shape, "has_table", False) and shape.has_table for shape in shapes)


def test_unknown_table_block_ref_is_rejected(tmp_path):
    spec = json.loads((PLANS / "pitch-10min.json").read_text(encoding="utf-8"))
    thesis = next(slide for slide in spec["slides"] if slide.get("archetype") == "title_thesis")
    thesis["table_ids"] = []
    thesis["content_blocks"] = [{"type": "table", "ref": "t-missing"}]
    path = tmp_path / "pitch.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(Exception, match="unknown table block"):
        pptx_build.load_spec(path)
