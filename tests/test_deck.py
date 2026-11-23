"""Spec 072 US7 — the 16:9 deck (T066/T067).

The deck is planned before it is written: a slide plan supplies one message per
slide, the body resolves against it, and the assembled deliverable is 720 × 405
pt. Negative cases mutate the committed fixture; geometry is measured, not
asserted, when Chrome is present.
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_deck  # noqa: E402
import measure_report  # noqa: E402
import render_report  # noqa: E402
import report_types as rt  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"
CHROME = render_report.chrome_bin().is_file()


@pytest.fixture(scope="module")
def deck():
    plan = check_deck.load_plan(FIXTURE)
    front = check_deck.load_front_matter(FIXTURE)
    body = (FIXTURE / "deck" / "body.html").read_text(encoding="utf-8")
    return plan, front, body


def test_fixture_deck_passes(deck):
    assert check_deck.validate(FIXTURE) == []


def test_deck_generates_without_a_portrait_report(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    for name in ("body.html", "front-matter.json", "outline.md"):
        (thesis / "report" / name).unlink(missing_ok=True)
    assert check_deck.validate(thesis) == []
    path = check_deck.assemble_deck(thesis)
    html = path.read_text(encoding="utf-8")
    assert path.is_file() and "slide cover" in html
    assert "publisher@agentii.ai" in html


def test_chart_token_is_a_valid_deck_exhibit():
    inner = ('<h2 class="slide-title">The gap narrows in every filed period</h2>'
             '<figure class="slide-exhibit" data-exhibit data-exhibit-ref="Exhibit 1">'
             '<div data-chart="peer_bars" data-spec=\'{"labels":["A","B","C"],'
             '"values":[1,2,3]}\' data-height="220"></div>'
             '<figcaption>Source: 10-K filings.</figcaption></figure>'
             '<footer class="slide-foot"><span>2 of 5</span></footer>')
    assert check_deck._gate_content_slide(2, inner, "Exhibit 1") == []


def test_chart_token_without_spec_is_refused():
    inner = ('<h2 class="slide-title">The gap narrows in every filed period</h2>'
             '<figure class="slide-exhibit" data-exhibit data-exhibit-ref="Exhibit 1">'
             '<div data-chart="peer_bars" data-height="220"></div>'
             '<figcaption>Source: 10-K filings.</figcaption></figure>'
             '<footer class="slide-foot"><span>2 of 5</span></footer>')
    problems = check_deck._gate_content_slide(2, inner, "Exhibit 1")
    assert any("no data-spec" in p for p in problems)


def test_chart_token_without_height_is_refused():
    inner = ('<h2 class="slide-title">The gap narrows in every filed period</h2>'
             '<figure class="slide-exhibit" data-exhibit data-exhibit-ref="Exhibit 1">'
             '<div data-chart="peer_bars" data-spec=\'{"labels":["A","B","C"],'
             '"values":[1,2,3]}\'></div>'
             '<figcaption>Source: 10-K filings.</figcaption></figure>'
             '<footer class="slide-foot"><span>2 of 5</span></footer>')
    problems = check_deck._gate_content_slide(2, inner, "Exhibit 1")
    assert any("data-height" in p for p in problems)


def test_chart_token_missing_required_data_is_refused():
    inner = ('<h2 class="slide-title">The gap narrows in every filed period</h2>'
             '<figure class="slide-exhibit" data-exhibit data-exhibit-ref="Exhibit 1">'
             '<div data-chart="peer_bars" data-spec=\'{"labels":["A","B","C"]}\' '
             'data-height="220"></div>'
             '<figcaption>Source: 10-K filings.</figcaption></figure>'
             '<footer class="slide-foot"><span>2 of 5</span></footer>')
    problems = check_deck._gate_content_slide(2, inner, "Exhibit 1")
    assert any("missing 'values'" in p for p in problems)


def test_unknown_chart_kind_is_refused_at_validation():
    inner = ('<h2 class="slide-title">The gap narrows in every filed period</h2>'
             '<figure class="slide-exhibit" data-exhibit data-exhibit-ref="Exhibit 1">'
             '<div data-chart="not_a_chart" data-spec=\'{}\' data-height="220"></div>'
             '<figcaption>Source: 10-K filings.</figcaption></figure>'
             '<footer class="slide-foot"><span>2 of 5</span></footer>')
    problems = check_deck._gate_content_slide(2, inner, "Exhibit 1")
    assert any("unknown kind" in p for p in problems)


def test_degenerate_chart_token_is_refused_at_validation():
    inner = ('<h2 class="slide-title">The gap narrows in every filed period</h2>'
             '<figure class="slide-exhibit" data-exhibit data-exhibit-ref="Exhibit 1">'
             '<div data-chart="peer_bars" data-spec=\'{"labels":["A","B"],'
             '"values":[1,2]}\' data-height="220"></div>'
             '<figcaption>Source: 10-K filings.</figcaption></figure>'
             '<footer class="slide-foot"><span>2 of 5</span></footer>')
    problems = check_deck._gate_content_slide(2, inner, "Exhibit 1")
    assert any("degenerate" in p and ">= 3" in p for p in problems)


def test_deck_assembly_renders_charts_at_slide_scale(tmp_path, monkeypatch):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    seen = {}
    original = check_deck.sr.render_chart_tokens

    def spy(content, *args, **kwargs):
        seen.update(kwargs)
        return original(content, *args, **kwargs)

    monkeypatch.setattr(check_deck.sr, "render_chart_tokens", spy)
    check_deck.assemble_deck(thesis)
    assert seen.get("viewport") == "slide"


def test_chart_token_renderer_respects_the_viewport(monkeypatch):
    import synthesize_report as sr
    seen = []

    def fake(kind, spec, *, viewport="portrait"):
        seen.append((kind, viewport))
        return "<svg/>"

    monkeypatch.setattr(sr.chart_render, "render_svg", fake)
    token = ('<div data-chart="peer_bars" '
             'data-spec=\'{"labels":["A","B"],"values":[1,2]}\' '
             'data-height="200"></div>')
    out = sr.render_chart_tokens(token, None, viewport="slide")
    assert seen == [("peer_bars", "slide")]
    assert "data:image/svg+xml;base64," in out


def test_deck_manifest_records_the_resolved_as_of(tmp_path, monkeypatch):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    monkeypatch.setattr(check_deck.rv, "research_as_of",
                        lambda *_a, **_k: "2026-09-09")
    check_deck.assemble_deck(thesis)
    manifest = json.loads((thesis / "deck" / "manifest.json").read_text())
    assert manifest["as_of"] == "2026-09-09"


def test_missing_plan_is_refused(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    (thesis / "deck" / "slide-plan.yaml").unlink()
    with pytest.raises(check_deck.DeckError) as exc:
        check_deck.load_plan(thesis)
    assert "slide-plan" in str(exc.value)


def test_label_title_is_refused(deck):
    plan, front, body = deck
    bad = body.replace(
        "NVDA's 74.9% gross margin is a peak, not a floor", "Market overview", 1)
    problems = check_deck.gate_body(bad, plan, front)
    assert any("label" in p for p in problems)


def test_multi_sentence_title_is_refused(deck):
    plan, front, body = deck
    bad = body.replace(
        "NVDA's 74.9% gross margin is a peak, not a floor",
        "Margins peaked. The premium is gone", 1)
    problems = check_deck.gate_body(bad, plan, front)
    assert any("more than one sentence" in p for p in problems)


def test_appendix_must_be_last_before_the_disclaimer(deck):
    plan, _front, _body = deck
    type_def = rt.get_type(rt.load_registry(), "thematic")
    bad = copy.deepcopy(plan)
    bad["slides"][10]["kind"] = "appendix"
    bad["slides"][10]["exemption"] = "appendix"
    problems = check_deck.gate_plan(bad, type_def)
    assert any("appendix must be the last" in p for p in problems)


def test_title_over_twenty_words_is_refused(deck):
    plan, front, body = deck
    bad = body.replace(
        "NVDA's 74.9% gross margin is a peak, not a floor",
        " ".join(["word"] * 21), 1)
    problems = check_deck.gate_body(bad, plan, front)
    assert any("20" in p for p in problems)


def test_content_slide_without_exhibit_is_refused(deck):
    plan, front, body = deck
    start = body.index('<figure class="slide-exhibit"')
    end = body.index("</figure>", start) + len("</figure>")
    bad = body[:start] + body[end:]
    problems = check_deck.gate_body(bad, plan, front)
    assert any("exhibits" in p for p in problems)


def test_slide_without_a_page_number_footer_is_refused(deck):
    plan, front, body = deck
    start = body.index('<footer class="slide-foot">')
    end = body.index("</footer>", start) + len("</footer>")
    bad = body[:start] + body[end:]
    problems = check_deck.gate_body(bad, plan, front)
    assert any("footer" in p for p in problems)


def test_content_slide_without_takeaway_still_reads_in_order(deck):
    plan, front, body = deck
    bad = body.replace(
        '  <p class="slide-takeaway">The filed margin is the high-water mark of the '
        'model-layer premium.</p>\n', "", 1)
    assert "slide-takeaway" not in bad.split('data-slide="4"', 1)[1].split(
        'data-slide="5"', 1)[0]
    problems = check_deck.gate_body(bad, plan, front)
    assert not any("reading order" in p or "does not read" in p for p in problems)


def test_exhibit_without_source_is_refused(deck):
    plan, front, body = deck
    bad = body.replace(
        "Source: NVDA FY2026 10-K. Units: USD; % of revenue.",
        "Source: internal. Units: USD.", 1)
    problems = check_deck.gate_body(bad, plan, front)
    # 'Source:' is still present; now remove it entirely to prove the gate.
    bad2 = body.replace(
        "<figcaption>Source: NVDA FY2026 10-K. Units: USD; % of revenue.</figcaption>",
        "<figcaption>Units: USD; % of revenue.</figcaption>", 1)
    problems2 = check_deck.gate_body(bad2, plan, front)
    assert problems == [] or not any("source" in p for p in problems)
    assert any("source" in p for p in problems2)


def test_divider_without_its_conclusion_is_refused(deck):
    plan, front, body = deck
    bad = body.replace(
        "The two margins are converging, so the model-layer premium is not durable.",
        "Section 1", 1)
    problems = check_deck.gate_body(bad, plan, front)
    assert any("section conclusion" in p for p in problems)


def test_exec_summary_pillars_map_to_distinct_sections(deck):
    plan, front, body = deck
    bad = body.replace('data-pillar data-section="sensing_durability"',
                       'data-pillar data-section="margin_convergence"', 1)
    problems = check_deck.gate_body(bad, plan, front)
    assert any("same section" in p for p in problems)


def test_exec_summary_needs_three_pillars(deck):
    plan, front, body = deck
    bad = body.replace(
        '<div class="pillar-tile" data-pillar data-section="positioning">'
        "<b>The position stays in sensing.</b>Until the gap stabilises, the model "
        "layer carries the risk.<span class=\"pillar-ref\">Section 3</span></div>",
        "", 1)
    problems = check_deck.gate_body(bad, plan, front)
    assert any("pillar" in p for p in problems)


def test_missing_speaker_notes_is_refused(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    (thesis / "deck" / "speaker-notes.md").unlink()
    problems = check_deck.gate_notes(thesis, check_deck.load_plan(thesis))
    assert any("speaker-notes" in p for p in problems)


def test_speaker_notes_must_cover_every_content_slide(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    notes = thesis / "deck" / "speaker-notes.md"
    text = notes.read_text(encoding="utf-8")
    text = text.split("## Slide 10")[0]
    notes.write_text(text, encoding="utf-8")
    problems = check_deck.gate_notes(thesis, check_deck.load_plan(thesis))
    assert any("slide 10" in p for p in problems)


def test_reassembly_is_equivalent_for_the_alias_path():
    import json
    check_deck.assemble_deck(FIXTURE)
    first = json.loads((FIXTURE / "deck" / "manifest.json").read_text())
    check_deck.assemble_deck(FIXTURE)
    second = json.loads((FIXTURE / "deck" / "manifest.json").read_text())
    for key in ("report_id", "format", "slide_plan_hash", "slide_count"):
        assert first[key] == second[key]


def test_stale_output_does_not_block_reassembly(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    (thesis / "deck-report.html").write_text(
        '<section class="slide" data-slide="99"></section>', encoding="utf-8")
    path = check_deck.assemble_deck(thesis)
    assert 'data-slide="99"' not in path.read_text(encoding="utf-8")


def test_stale_front_matter_is_refused(deck):
    plan, front, body = deck
    bad = copy.deepcopy(front)
    bad["body_hash"] = "0" * 64
    problems = check_deck.gate_front_matter(bad, plan, FIXTURE)
    assert any("stale" in p for p in problems)


def test_slide_budget_is_enforced(deck):
    plan, _front, _body = deck
    type_def = rt.get_type(rt.load_registry(), "thematic")
    small = copy.deepcopy(plan)
    small["slides"] = small["slides"][:6]
    problems = check_deck.gate_plan(small, type_def)
    assert any("budget" in p for p in problems)


def test_content_must_follow_its_own_divider(deck):
    plan, _front, _body = deck
    type_def = rt.get_type(rt.load_registry(), "thematic")
    bad = copy.deepcopy(plan)
    bad["slides"][3]["section"] = "sensing_durability"
    problems = check_deck.gate_plan(bad, type_def)
    assert any("deck-grammar" in p for p in problems)


def test_section_conclusions_must_be_mece(deck):
    plan, _front, _body = deck
    type_def = rt.get_type(rt.load_registry(), "thematic")
    bad = copy.deepcopy(plan)
    bad["sections"][1]["conclusion"] = bad["sections"][0]["conclusion"]
    problems = check_deck.gate_plan(bad, type_def)
    assert any("same conclusion" in p for p in problems)


def test_plan_numbers_must_be_contiguous(deck):
    plan, _front, _body = deck
    type_def = rt.get_type(rt.load_registry(), "thematic")
    bad = copy.deepcopy(plan)
    bad["slides"][3]["number"] = 8
    problems = check_deck.gate_plan(bad, type_def)
    assert any("contiguous" in p for p in problems)


def test_presentation_score_records_a_readability_file(tmp_path):
    import json
    import score_report_readability as sr
    check_deck.assemble_deck(FIXTURE)
    out = tmp_path / "readability.json"
    assert sr.main([str(FIXTURE / "deck-report.html"), "--presentation-score", "18",
                    "--presentation-previous", "20", "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["score"] == 18


def test_deck_presentation_rubric_reads_slides_not_pages():
    import score_report_readability as sr
    check_deck.assemble_deck(FIXTURE)
    html = (FIXTURE / "deck-report.html").read_text(encoding="utf-8")
    ev = sr.presentation_evidence(html)
    assert ev["format"] == "deck"
    assert ev["pages"] == 13
    assert ev["exhibits_complete"] == 6


def test_assembled_deck_has_cover_and_disclaimer_and_no_notes():
    path = check_deck.assemble_deck(FIXTURE)
    html = path.read_text(encoding="utf-8")
    assert html.count('class="slide cover"') == 1
    assert html.count('class="slide disclaimer"') == 1
    assert "The durable margin sits in the sensing layer" in html
    # Speaker notes are a separate artifact; a distinctive note phrase never prints.
    assert "This is the filed FY2026 margin" not in html
    assert html.rstrip().endswith("</html>")


@pytest.mark.skipif(not CHROME, reason="Chrome is required for slide geometry")
def test_measured_slide_geometry_is_sixteen_by_nine():
    check_deck.assemble_deck(FIXTURE)
    result = measure_report.measure(FIXTURE, "deck")
    assert len(result["slides"]) == 13
    for slide in result["slides"]:
        assert abs(slide["ratio"] - 16 / 9) <= 0.01
        assert slide["overflow"] is False
    assert result["problems"] == []
