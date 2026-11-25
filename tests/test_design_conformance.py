"""072/073 design parity at 4/3 and token conformance (FR-150–FR-157)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Pt

from office import pptx_build, pptx_check, pptx_tokens

pytestmark = pytest.mark.office

PLANS = Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans"
MODEL = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"
KIT = Path(__file__).resolve().parents[1]


@pytest.fixture
def deck(tmp_path):
    return pptx_build.build_deck(spec_path=PLANS / "pitch-12.json", out_path=tmp_path / "deck.pptx", model_path=MODEL)


def test_built_deck_is_token_conformant(deck):
    tokens = pptx_tokens.load_tokens()
    presentation = Presentation(deck["artifact"])
    issues = pptx_check.design_issues(presentation, tokens)
    assert issues == []


def test_undeclared_font_and_colour_fail(tmp_path, deck):
    presentation = Presentation(deck["artifact"])
    run = None
    for slide in presentation.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame and shape.text_frame.paragraphs[0].runs:
                run = shape.text_frame.paragraphs[0].runs[0]
                break
        if run:
            break
    run.font.name = "Comic Sans"
    run.font.size = Pt(37)
    issues = pptx_check.design_issues(presentation, pptx_tokens.load_tokens())
    assert any("Comic Sans" in issue for issue in issues)
    assert any("37" in issue for issue in issues)


def test_required_zones_exist(deck):
    presentation = Presentation(deck["artifact"])
    content = [slide for slide in presentation.slides if "/ 12" in " ".join(
        run.text for shape in slide.shapes if getattr(shape, "has_text_frame", False) and shape.has_text_frame
        for paragraph in shape.text_frame.paragraphs for run in paragraph.runs
    )]
    assert content
    zones = set()
    for slide in content:
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False) or not shape.has_text_frame:
                continue
            text = " ".join(run.text for paragraph in shape.text_frame.paragraphs for run in paragraph.runs)
            if text.startswith("Source:"):
                zones.add("source_footer")
            if "/ 12" in text:
                zones.add("page_number")
            if text.isupper() and len(text.split()) <= 3:
                zones.add("nav_band")
    assert {"source_footer", "page_number", "nav_band"} <= zones


def test_aspect_ratio_and_4_3_scale():
    tokens = pptx_tokens.load_tokens()
    assert tokens["pptx"]["width_pt"] / tokens["pptx"]["height_pt"] == pytest.approx(16 / 9)
    assert tokens["pptx"]["slide_width_in"] == pytest.approx(13.333)
    assert pptx_tokens.scaled_pt(tokens, tokens["deck"]["slide_width_pt"]) == pytest.approx(960, abs=0.01)


def test_shared_colour_and_font_roles_with_072():
    tokens = pptx_tokens.load_tokens()
    deck_072 = json.loads(
        (KIT / "plugins" / "vertical-plugins" / "scenarios" / "templates" / "design-tokens.json").read_text(encoding="utf-8")
    )
    for role in ("primary", "accent", "accent_foreground", "paper", "body_text"):
        assert tokens["color"][role].lower() == deck_072["color"][role].lower()
    assert "Georgia" in tokens["font"]["body"]
    assert "Courier New" in tokens["font"]["mono"]
    assert tokens["deck"]["slide_width_pt"] == deck_072["deck"]["slide_width_pt"]
    assert tokens["deck"]["slide_height_pt"] == deck_072["deck"]["slide_height_pt"]


def test_font_substitutions_declared():
    tokens = pptx_tokens.load_tokens()
    substitutions = tokens["pptx"]["font_substitutions"]
    assert substitutions["Georgia"] == "Times New Roman"
    assert substitutions["Courier New"] == "Courier New"


def test_072_html_deck_uses_the_same_tokens(tmp_path):
    from office import design_parity

    tokens = pptx_tokens.load_tokens()
    out = design_parity.render_072_deck(tokens, tmp_path / "deck-072.html")
    html = out.read_text(encoding="utf-8")
    assert f"--color-primary: {tokens['color']['primary']};" in html
    assert "--font-body:" in html
    assert "<!-- DECK_SLIDES -->" not in html
    assert design_parity.compare(tokens, tokens)["match"] is True


def test_firm_brand_parity_across_renderers(tmp_path):
    from office import design_parity

    firm = pptx_tokens.load_tokens(mode="firm-brand")
    html = design_parity.render_072_deck(firm, tmp_path / "firm-072.html")
    assert firm["color"]["primary"] in html.read_text(encoding="utf-8")
    default = pptx_tokens.load_tokens()
    differences = design_parity.compare(default, firm)["differences"]
    assert "primary" in differences
    assert "title_pt" not in differences  # the 4/3 geometry is shared


def test_firm_brand_mode_uses_its_own_tokens(tmp_path):
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    spec["theme_mode"] = "firm-brand"
    path = tmp_path / "firm.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    result = pptx_build.build_deck(spec_path=path, out_path=tmp_path / "firm.pptx", model_path=MODEL)
    firm = pptx_tokens.load_tokens(mode="firm-brand")
    manifest = __import__("office.manifest", fromlist=["load_manifest"]).load_manifest(Path(result["artifact"]))
    assert manifest["tokens"]["hash"] == __import__("office.manifest", fromlist=["sha256_file"]).sha256_file(pptx_tokens.token_path("firm-brand"))
    assert any("firm-brand" in warning for warning in manifest["warnings"])
    assert result["gates"]["design-conformance"] == "pass"


def test_check_pptx_uses_firm_tokens_for_a_firm_deck(tmp_path):
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    spec["theme_mode"] = "firm-brand"
    path = tmp_path / "firm.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    built = pptx_build.build_deck(spec_path=path, out_path=tmp_path / "firm.pptx", model_path=MODEL)
    report = pptx_check.check_deck(Path(built["artifact"]), render_dir=tmp_path / "render")
    assert report["gates"]["design-conformance"] == "pass", report["design"]
    assert report["ok"] is True, report["issues"]


def test_corrupt_manifest_does_not_silently_default_tokens(tmp_path):
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    spec["theme_mode"] = "firm-brand"
    path = tmp_path / "firm.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    built = pptx_build.build_deck(spec_path=path, out_path=tmp_path / "firm.pptx", model_path=MODEL)
    manifest_file = Path(str(built["artifact"]) + ".manifest.json")
    payload = json.loads(manifest_file.read_text(encoding="utf-8"))
    payload["tokens"]["hash"] = "sha256:" + "0" * 64
    manifest_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    report = pptx_check.check_deck(Path(built["artifact"]), render_dir=tmp_path / "render")
    assert report["ok"] is False
    assert any("manifest" in issue.lower() for issue in report["issues"])
