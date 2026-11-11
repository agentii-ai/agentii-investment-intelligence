"""Spec 072 FR-010/FR-017 — cover metadata and contents page numbers.

Two defects found on the first real-data pilot: the cover printed `As of —`
(and the manifest fell back to `1970-01-01`) when a single-stock thesis had no
`_cross/*_synthesis.md`, and the mechanical contents list carried no page
numbers. Both are reader-facing; both are tested here.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import report_types as rt  # noqa: E402
import report_v2 as rv  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"


def _thesis(tmp_path: Path) -> Path:
    thesis = tmp_path / "thesis"
    (thesis / "report").mkdir(parents=True)
    (thesis / "artifacts" / "TST").mkdir(parents=True)
    return thesis


def test_as_of_prefers_the_front_matter(tmp_path):
    thesis = _thesis(tmp_path)
    as_of = rv.research_as_of(
        thesis, {"as_of": "2026-09-30"},
        {"as_of": "2026-06-30"}, "2026-11-11")
    assert as_of == "2026-06-30"


def test_as_of_falls_back_to_the_newest_artifact_date(tmp_path):
    thesis = _thesis(tmp_path)
    (thesis / "artifacts" / "TST" / "old.md").write_text(
        "---\nevent_date: 2026-05-04\n---\n", encoding="utf-8")
    (thesis / "artifacts" / "TST" / "new.md").write_text(
        "---\nperiod_end: 2026-08-05\n---\n", encoding="utf-8")
    assert rv.research_as_of(thesis, {}, {}, "2026-11-11") == "2026-08-05"


def test_as_of_never_falls_back_to_1970(tmp_path):
    thesis = _thesis(tmp_path)
    assert rv.research_as_of(thesis, {}, {}, "2026-11-11") == "2026-11-11"


def test_cover_omits_the_constitution_row_when_there_is_no_pin(tmp_path):
    thesis = _thesis(tmp_path)
    for name in ("report/outline.md", "report/body.html"):
        src = FIXTURE / name
        if src.is_file():
            (thesis / name).write_bytes(src.read_bytes())
    facts = {"name": "Test", "claim": "", "pin": "", "as_of": "2026-11-11",
             "universe": [], "entry_count": None, "company": "Test Co",
             "sector": "Research | Global"}
    front = {"title": "Test", "lede": "A test lede.", "key_takeaways": []}
    import json
    (thesis / "report" / "front-matter.json").write_text(
        json.dumps(front), encoding="utf-8")
    pages = ('<section class="page" data-report-page="3" id="page-3">'
             '<h2>Claim</h2><p>Body.</p></section>')
    html = rv.build_html_v2(
        thesis, pages, front, facts, rt.get_type(rt.load_registry(), "thematic"),
        rt.load_registry(), "hash", "2026-11-11 00:00 UTC",
        overflow_method="approximate", with_toc=False, total=3)
    assert "Constitution" not in html
    assert 'id="cover-pin"' not in html
    assert "2026-11-11" in html.split('id="cover-as-of"', 1)[1][:40]


def test_cover_pin_is_optional_in_the_zone_gate():
    import measure_report
    result = {"artifact": "report",
              "pages": [{"page": 3, "fill": 0.75, "overflow": False}],
              "external": [],
              "cover": {"height": 1000, "left": {"w": 618}, "right": {"w": 382},
                        "ratio": 1.618, "left_share": 0.618,
                        "missing": ["cover-pin"], "empty": [],
                        "right_fits": True, "motif": False}}
    assert measure_report._problems(result) == []


def test_contents_entries_carry_their_page_number():
    page = rv._toc_page([(3, "First chapter"), (7, "Second chapter")],
                        9, "THESIS", "001")
    assert 'class="toc-pageno"' in page
    assert ">03<" in page and ">07<" in page
