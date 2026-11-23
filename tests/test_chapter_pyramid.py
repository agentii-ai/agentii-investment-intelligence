"""Spec 072 US4 — chapters are arguments (T044/T045).

Every chapter heading is a one-sentence conclusion, every chapter carries 2–4
evidence-backed pillars and an implication, and reader-facing process metadata
is banned outside the method chapter. Negative fixtures mutate the committed
fixture; each test names the gate it proves.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import report_types as rt  # noqa: E402
import report_v2 as rv  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"
BODY = (FIXTURE / "report" / "body.html").read_text(encoding="utf-8")
TYPE = rt.get_type(rt.load_registry(), "thematic")


def test_fixture_chapters_pass():
    assert rv.gate_chapters(BODY, TYPE) == []


def test_label_heading_is_refused():
    bad = BODY.replace(
        "The two margins are converging, so the model premium is not durable",
        "Overview", 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("label" in p for p in problems)


def test_multi_sentence_heading_is_refused():
    bad = BODY.replace(
        "The two margins are converging, so the model premium is not durable",
        "Margins converged. The premium is gone", 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("more than one sentence" in p for p in problems)


def test_heading_over_thirty_words_is_refused():
    bad = BODY.replace(
        "The two margins are converging, so the model premium is not durable",
        " ".join(["word"] * 31), 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("30" in p for p in problems)


def test_single_pillar_is_refused():
    bad = re.sub(r'<li data-pillar="P[23]">.*?</li>\s*', '', BODY, count=2, flags=re.S)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("2–4" in p or "2-4" in p or "1 pillars" in p for p in problems)


def test_five_pillars_is_refused():
    first = re.search(r'<ol class="pillars">(.*?)</ol>', BODY, re.S).group(1)
    bad = BODY.replace(first, first + first, 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("2–4" in p or "2-4" in p for p in problems)


def test_pillar_that_is_a_label_is_refused():
    bad = BODY.replace(
        "<b>NVDA's 74.9% gross margin is the high-water mark.</b>",
        "<b>Revenue $28.5B</b>", 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("pillar" in p and "label" in p for p in problems)


def test_pillar_without_evidence_is_refused():
    bad = BODY.replace('<span class="evidence">Exhibit 1</span>',
                       '<span>no evidence</span>', 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("evidence" in p for p in problems)


def test_two_openers_in_one_chapter_are_refused():
    first = re.search(r'<section class="page" data-chapter="story_in_numbers">.*?</section>',
                      BODY, re.S).group(0)
    bad = BODY.replace(first, first + first, 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("openers" in p for p in problems)


def test_duplicate_chapter_headings_are_refused():
    heads = re.findall(r'<h2 data-chapter-heading>(.*?)</h2>', BODY)
    bad = BODY.replace(heads[1], heads[0], 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("same conclusion" in p for p in problems)


def test_missing_required_chapter_is_named():
    bad = re.sub(r'<section class="page" data-chapter="coverage_and_method">.*?</section>',
                 '', BODY, flags=re.S)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("coverage_and_method" in p for p in problems)


def test_chapter_must_be_declared_in_the_outline(tmp_path):
    import shutil
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    outline = thesis / "report" / "outline.md"
    outline.write_text(outline.read_text(encoding="utf-8").replace(
        "stock_implications", "equity_view"), encoding="utf-8")
    problems = rv.gate_outline_body_mapping(thesis, BODY)
    assert any("stock_implications" in p for p in problems)


def test_page_without_chapter_is_refused():
    bad = BODY + '\n<section class="page"><p>orphan</p></section>\n'
    problems = rv.gate_chapters(bad, TYPE)
    assert any("no data-chapter" in p for p in problems)


def test_placeholder_chapter_with_a_reason_is_accepted():
    bad = BODY.replace(
        '<section class="page" data-chapter="what_would_change">',
        '<section class="page" data-chapter="what_would_change" '
        'data-placeholder="awaiting the FY2027 filing">', 1)
    assert rv.gate_chapters(bad, TYPE) == []


def test_placeholder_is_exempt_from_chapter_page_minimum():
    import re
    pages = re.findall(
        r'<section class="page" data-chapter="evidence_chapters">.*?</section>',
        BODY, re.S)
    placeholder = ('<section class="page" data-chapter="evidence_chapters" '
                   'data-placeholder="No comparable filing this window">'
                   '<p>The evidence chapter is deferred for this period.</p></section>')
    bad = BODY
    for page in pages:
        bad = bad.replace(page, "", 1)
    bad = bad.replace(
        '<section class="page" data-chapter="stock_implications">',
        placeholder + '\n<section class="page" data-chapter="stock_implications">', 1)
    assert rv.gate_chapters(bad, TYPE) == []


def test_placeholder_without_a_reason_is_refused():
    bad = BODY.replace(
        '<section class="page" data-chapter="what_would_change">',
        '<section class="page" data-chapter="what_would_change" '
        'data-placeholder="">', 1)
    problems = rv.gate_chapters(bad, TYPE)
    assert any("no reason" in p for p in problems)


def test_tracker_categories_are_required_in_order():
    tracker = rt.get_type(rt.load_registry(), "tracker")
    body = ('<section class="page" data-chapter="exhibits_by_category">'
            '<p>new and completed only</p></section>')
    problems = rv.gate_type_specific(body, tracker)
    assert any("suspended" in p for p in problems)


def test_tracker_category_needs_an_exhibit_or_a_placeholder():
    tracker = rt.get_type(rt.load_registry(), "tracker")
    cats = tracker["change_categories"]
    body = ('<section class="page" data-chapter="exhibits_by_category">'
            f'<h3>{cats[0]}</h3><figure data-exhibit></figure>'
            + "".join(f"<h3>{c}</h3><p>No changes this period.</p>"
                      for c in cats[1:])
            + "</section>")
    assert rv.gate_type_specific(body, tracker) == []


def test_tracker_category_without_exhibit_or_placeholder_is_refused():
    tracker = rt.get_type(rt.load_registry(), "tracker")
    cats = tracker["change_categories"]
    body = ('<section class="page" data-chapter="exhibits_by_category">'
            + "".join(f"<h3>{c}</h3><p>Nothing to report.</p>" for c in cats)
            + "</section>")
    problems = rv.gate_type_specific(body, tracker)
    assert any("neither an exhibit nor" in p for p in problems)


def test_market_share_exhibit_must_state_its_definition():
    ms = rt.get_type(rt.load_registry(), "market_share")
    body = ('<section class="page" data-chapter="share_tables">'
            '<figure data-exhibit data-exhibit-title="Share" '
            'data-exhibit-takeaway="The leader holds the largest position in the '
            'segment this year" data-exhibit-source="10-K" '
            'data-exhibit-units="%" data-exhibit-period="FY2026">'
            '<table><tr><td>1</td></tr></table></figure></section>')
    problems = rv.gate_type_specific(body, ms)
    assert any("share definition" in p for p in problems)


def test_reader_facing_process_metadata_is_refused():
    bad = BODY.replace("The comparison uses the earliest",
                       "The retrieval log shows the comparison uses the earliest", 1)
    problems = rv.gate_process_metadata(bad)
    assert any("retrieval" in p for p in problems)


def test_process_metadata_is_allowed_in_coverage_and_method():
    bad = BODY.replace("The method is deliberately narrow",
                       "The retrieval log records the method is deliberately narrow", 1)
    assert rv.gate_process_metadata(bad) == []
