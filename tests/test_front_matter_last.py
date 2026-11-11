"""Spec 072 US3 — front matter authored last (T037/T038).

The body hash is the ordering contract: front matter pins the final body, so a
body edit after authoring is stale (exit 4), and every Key Takeaway must resolve
to a page that actually carries its numbers. The negative fixtures mutate copies
of the committed fixture; no negative case is prose-simulated.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import report_v2 as rv  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"


@pytest.fixture(scope="module")
def artifacts():
    body = (FIXTURE / "report" / "body.html").read_text(encoding="utf-8")
    front = rv.load_front_matter(FIXTURE)
    numbered = rv._renumber_pages_start(rv._renumber_exhibits(body), 3)
    return body, front, numbered


def test_fixture_front_matter_passes(artifacts):
    body, front, numbered = artifacts
    assert rv.gate_front_matter(front, body, numbered, 3) == []


def test_body_hash_is_pinned(artifacts):
    body, front, _ = artifacts
    assert front["body_hash"] == rv.body_hash_from_text(body)


def test_stale_body_is_refused(artifacts):
    body, front, numbered = artifacts
    stale = body + "\n<p>A late edit.</p>\n"
    problems = rv.gate_front_matter(front, stale, numbered, 3)
    assert any("stale" in p for p in problems)


def test_unmatched_number_is_refused(artifacts):
    body, front, numbered = artifacts
    bad = copy.deepcopy(front)
    bad["key_takeaways"][0]["text"] = bad["key_takeaways"][0]["text"] + " 999.9"
    problems = rv.gate_front_matter(bad, body, numbered, 3)
    assert any("999.9" in p for p in problems)


def test_unresolvable_anchor_is_refused(artifacts):
    body, front, numbered = artifacts
    bad = copy.deepcopy(front)
    bad["key_takeaways"][0]["anchor"] = {"chapter_id": "does_not_exist"}
    problems = rv.gate_front_matter(bad, body, numbered, 3)
    assert any("anchor" in p for p in problems)


def test_hand_authored_toc_is_refused(artifacts):
    body, front, numbered = artifacts
    bad_body = body + '\n<div class="toc">Contents</div>\n'
    bad_front = copy.deepcopy(front)
    bad_front["body_hash"] = rv.body_hash_from_text(bad_body)
    problems = rv.gate_front_matter(bad_front, bad_body, numbered, 3)
    assert any("hand-authored" in p or "TOC" in p for p in problems)


def test_lede_may_not_introduce_evidence(artifacts):
    body, front, numbered = artifacts
    bad = copy.deepcopy(front)
    bad["lede"] = ("Quantum teleportation and lunar permitting drive the "
                   "conclusion without appearing anywhere in the body.")
    problems = rv.gate_front_matter(bad, body, numbered, 3)
    assert any("lede introduces" in p for p in problems)


def test_lede_over_ninety_words_is_refused(artifacts):
    body, front, numbered = artifacts
    bad = copy.deepcopy(front)
    bad["lede"] = " ".join(["word"] * 91)
    problems = rv.gate_front_matter(bad, body, numbered, 3)
    assert any("90" in p for p in problems)


def test_more_than_five_takeaways_is_refused(artifacts):
    body, front, numbered = artifacts
    bad = copy.deepcopy(front)
    bad["key_takeaways"] = bad["key_takeaways"] * 2
    problems = rv.gate_front_matter(bad, body, numbered, 3)
    assert any("3–5" in p for p in problems)


def test_takeaway_over_thirty_words_is_refused(artifacts):
    body, front, numbered = artifacts
    bad = copy.deepcopy(front)
    bad["key_takeaways"][0]["text"] = " ".join(["word"] * 31)
    problems = rv.gate_front_matter(bad, body, numbered, 3)
    assert any("limit is 30" in p for p in problems)


def test_legacy_content_html_is_read_as_body_but_front_matter_still_required(tmp_path):
    import shutil
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    (thesis / "report" / "body.html").rename(thesis / "report" / "content.html")
    assert rv.validate_v2(thesis) == []
    (thesis / "report" / "front-matter.json").unlink()
    with pytest.raises(rv.FrontMatterError):
        rv.validate_v2(thesis)


def test_front_matter_gate_honours_a_no_toc_start_page(artifacts):
    body, front, _ = artifacts
    numbered = rv._renumber_pages_start(rv._renumber_exhibits(body), 2)
    assert rv.gate_front_matter(front, body, numbered, 2) == []


def test_anchor_resolver_maps_numbers_to_pages(artifacts):
    _, _, numbered = artifacts
    anchors = rv._resolve_anchors(numbered, 3)
    assert anchors["chapter"]["story_in_numbers"] == 3
    assert anchors["exhibit"]["1"] == 3
