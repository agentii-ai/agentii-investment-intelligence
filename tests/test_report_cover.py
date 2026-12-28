"""Spec 072 US2 — the two-column cover (T029/T030).

The cover is measured, not asserted: Chrome reports the left/right rects, the
required zones, the motif and external resources; the gate reads those numbers.
The negative fixtures are fabricated measurement dicts so the gate is proven even
where Chrome is absent (those cases fail closed, never silently pass).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import measure_report  # noqa: E402
import render_report  # noqa: E402
import report_types  # noqa: E402
import report_v2  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"
CHROME = render_report.chrome_bin().is_file()


@pytest.fixture(scope="module")
def assembled():
    path, _shash, degraded = report_v2.assemble_v2(FIXTURE)
    assert path.is_file() and not degraded
    return path


def test_cover_names_the_type_and_registry_version(assembled):
    html = assembled.read_text(encoding="utf-8")
    registry = report_types.load_registry()
    assert f"registry {registry['registry_version']}" in html
    assert "THESIS" in html


def test_cover_has_two_columns_and_required_zones(assembled):
    html = assembled.read_text(encoding="utf-8")
    assert 'class="cover-grid"' in html or "cover-left" in html
    assert "cover-right" in html
    for zone in ("cover-title", "cover-claim", "cover-takeaways", "cover-dateline",
                 "cover-logo", "cover-badge", "cover-versions", "cover-universe"):
        assert f'id="{zone}"' in html, f"cover zone {zone} is missing"


def test_cover_is_typographic_no_motif(assembled):
    html = assembled.read_text(encoding="utf-8").lower()
    assert "spiral" not in html
    assert "cover-motif" not in html
    assert "data-cover-motif" not in html


def test_whats_changed_zone_exists_and_hides_when_empty(assembled):
    html = assembled.read_text(encoding="utf-8")
    assert 'id="cover-changed"' in html
    assert "What's Changed" not in html  # fixture has no changes this period


def test_broken_logo_asset_fails_loudly(tmp_path):
    import shutil
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    assets = thesis / "report" / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "logo.png").write_bytes(b"not a png")
    with pytest.raises(ValueError) as exc:
        report_v2._logo(thesis, "NVDA")
    assert "readable PNG" in str(exc.value)


def test_ticker_identity_is_logo_or_wordmark(assembled):
    html = assembled.read_text(encoding="utf-8")
    has_logo = 'class="cover-logo"' in html and "data:image/" in html
    has_wordmark = 'class="cover-logo-wordmark"' in html
    assert has_logo or has_wordmark


def test_cover_names_type_call_tickers_and_date(assembled):
    html = assembled.read_text(encoding="utf-8")
    page1 = html.split('data-report-page="2"', 1)[0]
    assert "THESIS" in page1
    assert "Fixture Thesis" in page1
    assert "NVDA" in page1 and "ISRG" in page1
    assert "2026-11-01" in page1  # as-of


def test_contents_is_page_two(assembled):
    html = assembled.read_text(encoding="utf-8")
    page2 = html.split('data-report-page="2"', 1)[1][:3000]
    assert "Contents" in page2 or "CONTENTS" in page2


def test_deliverable_is_one_offline_file(assembled):
    import re
    html = assembled.read_text(encoding="utf-8")
    assert not re.search(r'<img\b[^>]*src="https?:', html, re.I)
    assert not re.search(r'<script\b[^>]*src="https?:', html, re.I)
    assert not re.search(r'<link\b[^>]*href="https?:', html, re.I)


def test_universe_is_compact_above_forty():
    facts = {"universe": [(f"T{i}", 100 - i) for i in range(50)]}
    html = report_v2._universe_html(facts)
    assert "and 30 more" in html


def test_full_universe_moves_to_the_contents_page_above_forty():
    facts = {"universe": [(f"T{i}", 100 - i) for i in range(50)]}
    page = report_v2._toc_page([(3, "Chapter")], 12, "THESIS", "001", facts)
    assert "toc-universe" in page
    assert "T49" in page and "T45" in page


@pytest.mark.skipif(not CHROME, reason="Chrome is required for real-layout measurement")
def test_measured_cover_is_golden(assembled):
    result = measure_report.measure(FIXTURE, "report")
    assert abs(result["cover"]["ratio"] - 1.618) <= 0.06
    assert result["cover"]["missing"] == []
    assert result["cover"]["motif"] is False
    assert result["cover"]["right_fits"] is True
    assert 60 <= result["line_length"] <= 80


# ── negative fixtures (fabricated measurements) ─────────────────────────────

def _result(**cover):
    base = {"pages": [], "slides": [], "external": [],
            "cover": {"height": 1000, "left": {"w": 618}, "right": {"w": 382},
                      "ratio": 1.618, "left_share": 0.618, "missing": [],
                      "right_fits": True, "motif": False}}
    base["cover"].update(cover)
    return base


def test_gate_refuses_a_missing_zone():
    problems = measure_report._problems(_result(missing=["cover-logo"]))
    assert any("cover-logo" in p for p in problems)


def test_gate_refuses_ratio_drift():
    problems = measure_report._problems(_result(ratio=1.35))
    assert any("golden-ratio" in p for p in problems)


def test_gate_refuses_left_share_drift():
    problems = measure_report._problems(_result(left_share=0.55))
    assert any("61.8" in p for p in problems)


def test_gate_refuses_an_empty_zone():
    problems = measure_report._problems(_result(empty=["cover-title"]))
    assert any("present but empty" in p for p in problems)


def test_gate_refuses_a_motif():
    problems = measure_report._problems(_result(motif=True))
    assert any("motif" in p for p in problems)


def test_gate_refuses_external_resources():
    result = _result()
    result["external"] = ["img https://example.com/logo.png"]
    problems = measure_report._problems(result)
    assert any("external" in p for p in problems)
