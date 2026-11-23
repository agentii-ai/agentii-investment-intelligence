"""Spec 072 US5 — exhibits and density (T051/T052).

Every exhibit carries a title, takeaway, source, units and period; numbering is
mechanical and the caption moves with it; a table exhibit is not a drawn chart
and must not be judged by the chart-caption rule. Density is measured on real
layout and fails when more than 10% of body pages sit outside 65–92%.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import measure_report  # noqa: E402
import report_types as rt  # noqa: E402
import report_v2 as rv  # noqa: E402
import synthesize_report as sr  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"
BODY = (FIXTURE / "report" / "body.html").read_text(encoding="utf-8")
TYPE = rt.get_type(rt.load_registry(), "thematic")


def test_fixture_exhibits_pass():
    assert rv.gate_exhibits(BODY, TYPE) == []


def test_missing_attribute_is_named():
    bad = BODY.replace(' data-exhibit-units="USD; %"', "", 1)
    problems = rv.gate_exhibits(bad, TYPE)
    assert any("data-exhibit-units" in p for p in problems)


def test_exhibit_takeaway_that_is_a_value_is_refused():
    bad = BODY.replace(
        'data-exhibit-takeaway="The model layer\'s 74.9% margin is the high-water '
        'mark, not a floor."', 'data-exhibit-takeaway="74.9%"', 1)
    problems = rv.gate_exhibits(bad, TYPE)
    assert any("interpretation" in p for p in problems)


def test_exhibit_floor_is_enforced():
    bare = BODY
    bare = __import__("re").sub(r"<figure\b.*?</figure>", "", bare, flags=__import__("re").S)
    problems = rv.gate_exhibits(bare, TYPE)
    assert any("requires at least" in p for p in problems)


def test_evidence_chapter_without_exhibit_is_named():
    import re
    pages = re.findall(
        r'<section class="page" data-chapter="evidence_chapters">.*?</section>',
        BODY, re.S)
    bad = BODY
    for page in pages:
        bare = re.sub(r"<figure\b.*?</figure>", "", page, flags=re.S)
        bad = bad.replace(page, bare)
    problems = rv.gate_exhibits(bad, TYPE)
    assert any("evidence_chapters" in p for p in problems)


def test_numbering_moves_the_caption_too():
    numbered = rv._renumber_exhibits(BODY)
    attrs = [int(n) for n in __import__("re").findall(r'data-exhibit="(\d+)"', numbered)]
    captions = [int(n) for n in __import__("re").findall(
        r"<figcaption>[^<]*Exhibit\s+(\d+)", numbered)]
    assert attrs == list(range(1, len(attrs) + 1))
    assert captions == attrs


def test_table_exhibit_is_not_judged_as_a_chart():
    assert sr._gate_charts(BODY) == []


def test_exhibit_values_must_come_from_the_pack():
    bad = BODY.replace("<td>74.9%</td>", "<td>99.9%</td>", 1)
    problems = rv.gate_exhibit_provenance(bad, FIXTURE)
    assert any("absent from the pack" in p for p in problems)


def test_fixture_exhibits_are_provenanced():
    assert rv.gate_exhibit_provenance(BODY, FIXTURE) == []


def test_fallback_svg_draws_every_kind_with_provenance():
    import chart_render
    cases = {
        "peer_bars": {"labels": ["A", "B", "C"], "values": [1, 2, 3]},
        "kpi_trend": {"x": [1, 2, 3], "y": [1, 2, 4]},
        "football_field": {"labels": ["A", "B"], "lows": [10, 20],
                           "highs": [15, 30]},
        "scatter": {"x": [1, 2, 3], "y": [2, 3, 5]},
        "scenario_tree": {"edges": [([0, 0], [1, 1]), ([0, 0], [1, -1])]},
    }
    for kind, data in cases.items():
        data = dict(data, title="A chart", units="%", source="10-K")
        svg = chart_render._fallback_svg(kind, data)
        assert svg.startswith("<svg") and "A chart" in svg
        assert "Units: %" in svg and "Source: 10-K" in svg, kind
        assert "<rect" in svg or "<circle" in svg or "<polyline" in svg, kind


def test_two_point_chart_is_refused():
    import chart_render
    with pytest.raises(ValueError):
        chart_render.render_svg("kpi_trend", {"x": [1, 2], "y": [1, 2]})


def test_report_validation_refuses_a_two_point_chart_token():
    body = ('<section class="page" data-chapter="evidence">'
            '<figure data-exhibit><div data-chart="peer_bars" '
            'data-spec=\'{"labels":["A","B"],"values":[1,2]}\' '
            'data-height="200"></div></figure></section>')
    problems = sr._validate_content(body, "")
    assert any("needs >= 3" in p for p in problems)


def test_chart_spec_apostrophe_is_html_escaped():
    token = ('<div data-chart="peer_bars" data-spec=\'{"title":"Lilly&#39;s revenue",'
             '"labels":["A","B","C"],"values":[1,2,3],"units":"USD","source":"10-K"}\' '
             'data-height="200"></div>')
    body = f'<section class="page" data-chapter="evidence"><figure data-exhibit>{token}</figure></section>'
    problems = sr._validate_content(body, "")
    assert not any("data-spec" in p or "chart" in p for p in problems)
    assert "data:image/svg+xml;base64," in sr.render_chart_tokens(token)


def test_chart_without_units_in_caption_is_refused():
    chart = """<figure><img src="data:image/png;base64,AA" alt="A chart of revenue">
    <figcaption>Exhibit 1 — Revenue over time for the segment</figcaption></figure>"""
    problems = sr._gate_charts(chart)
    assert any("UNIT" in p for p in problems)


def test_text_only_takeaways_must_state_why():
    takeaways = rt.get_type(rt.load_registry(), "takeaways")
    body = ('<section class="page" data-chapter="company_takeaways">'
            '<p>The event changed nothing this period.</p></section>')
    problems = rv.gate_exhibits(body, takeaways)
    assert any("text-only" in p and "state why" in p for p in problems)


def test_text_only_takeaways_with_a_reason_pass():
    takeaways = rt.get_type(rt.load_registry(), "takeaways")
    body = ('<section class="page" data-chapter="company_takeaways">'
            '<p>This is a text-only debrief because the event carried no '
            'quantitative disclosure.</p></section>')
    assert not any("text-only" in p for p in rv.gate_exhibits(body, takeaways))


def _pages(fills):
    return {"pages": [{"page": i + 1, "chapter": "c", "fill": f, "overflow": False}
                      for i, f in enumerate(fills)],
            "slides": [], "external": [], "cover": None}


def test_density_fails_when_more_than_ten_percent_are_outside():
    problems = measure_report._problems(_pages([0.8, 0.8, 0.4, 0.8]))
    assert any("65–92%" in p for p in problems)


def test_density_tolerates_one_short_page_in_ten():
    problems = measure_report._problems(_pages([0.8] * 9 + [0.4]))
    assert not any("65–92%" in p for p in problems)


def test_eight_page_report_requires_contents_on_page_two():
    result = _pages([0.8] * 8)
    result["artifact"] = "report"
    result["line_length"] = 70
    result["contents"] = {"page": None}
    problems = measure_report._problems(result)
    assert any("contents on page 2" in p for p in problems)


def test_line_length_outside_sixty_to_eighty_is_refused():
    result = _pages([0.8] * 10)
    result["artifact"] = "report"
    result["contents"] = {"page": 2}
    result["line_length"] = 96
    problems = measure_report._problems(result)
    assert any("characters per line" in p for p in problems)


def test_overflow_page_is_named():
    result = _pages([0.8])
    result["pages"][0]["overflow"] = True
    problems = measure_report._problems(result)
    assert any("page 1" in p and "past the page bottom" in p for p in problems)
