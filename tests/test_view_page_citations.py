"""Spec 072 US8 — view-page citations across all registered classes
(T077/T078, FR-090–FR-095, SC-016/SC-017).

Every citation hyperlink is a full `agentii.ai/v/{owner}/{citation_id}/{page?}`
URL whose owner key is the contract's polymorphic subject key (ticker, ChEMBL
id, `universe`, NDA/device, …). Classes are registry-driven (the offline family
table); the gates are `citation-antifabrication`, `citation-coverage`,
`view-pages` and `deck-citations`; the View pages / Sources appendix is
assembler-owned and sits immediately before the disclaimer.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_deck  # noqa: E402
import report_v2 as rv  # noqa: E402
import synthesize_report as sr  # noqa: E402
import view_pages as vp  # noqa: E402

CITATIONS = ROOT / "tests" / "fixtures" / "072" / "citations"
NEGATIVE = json.loads((CITATIONS / "negative.json").read_text(encoding="utf-8"))
BODY = (CITATIONS / "report" / "body.html").read_text(encoding="utf-8")
DECK = (CITATIONS / "deck" / "body.html").read_text(encoding="utf-8")


def _copy(tmp_path) -> Path:
    thesis = tmp_path / "citations"
    shutil.copytree(CITATIONS, thesis)
    src = thesis / "report" / "sources.json"
    if not src.is_file():
        sr.pack(thesis)
    return thesis


# ── family table + resolution ───────────────────────────────────────────────

def test_families_table_is_versioned_and_loaded():
    fams = vp.load_families()
    assert fams["version"]
    assert any(f["owner_type"] == "chembl" for f in fams["owner_families"])
    assert any(c["class"] == "document" for c in fams["citation_classes"])


def test_resolves_ticker_document_citation():
    info = vp.resolve("https://agentii.ai/v/NVDA/sec101/4")
    assert info and info["class"] == "document"
    assert info["owner_family"] == "company" and info["owner"] == "NVDA"
    assert info["citation_id"] == "sec101" and info["page"] == "4"


def test_resolves_drug_knowledge_card_and_universe_snapshot():
    med = vp.resolve("https://agentii.ai/v/CHEMBL998/med1/page1")
    assert med and med["class"] == "drug_knowledge_card"
    assert med["owner_family"] == "chembl"
    uni = vp.resolve("https://agentii.ai/v/universe/drugs1/page1")
    assert uni and uni["class"] == "universe_snapshot"
    assert uni["owner_family"] == "universe"


def test_resolves_drug_application_and_device_owner_families():
    nda = vp.resolve("https://agentii.ai/v/NDA125514/fda245/2")
    assert nda and nda["owner_family"] == "drug_application"
    assert nda["class"] == "document" and nda["citation_id"] == "fda245"
    dev = vp.resolve("https://agentii.ai/v/K123456/fda77/page1")
    assert dev and dev["owner_family"] == "device" and dev["class"] == "document"


def test_malformed_citation_class_fails():
    bad_url = NEGATIVE["malformed_citation_class"]["url"]
    assert vp.resolve(bad_url) is None
    bad = BODY.replace("https://agentii.ai/v/NVDA/sec101/4", bad_url, 1)
    problems = vp.gate_antifabrication(bad, vp.sources_for(CITATIONS))
    assert any("does not resolve" in p for p in problems)


def test_family_table_drift_against_spec_041_contracts():
    spec041 = ROOT.parent / "specs" / "041-data-pipelines-fmp" / "contracts"
    if not spec041.is_dir():
        pytest.skip("spec 041 contracts dir not available (parent checkout absent)")
    text = "\n".join((spec041 / n).read_text(encoding="utf-8")
                     for n in ("citation-url.md", "medical-viewer.md")
                     if (spec041 / n).is_file())
    assert "agentii.ai/v/{owner}/{citation_id}/{page" in text
    examples = {"company": "AAPL", "chembl": "CHEMBL1234",
                "drug_application": "NDA125514", "device": "K123456",
                "drug_ingredient": "ing:UNII-7B1R6S00Q3",
                "adcom_meeting": "20181010_AADPAC_test-meeting",
                "universe": "universe", "case": "cases",
                "knowledge": "knowledge", "strategy": "strategies"}
    for fam in vp.load_families()["owner_families"]:
        ex = examples.get(fam["owner_type"])
        assert ex and re.fullmatch(fam["pattern"], ex, re.ASCII)


# ── citation-antifabrication gate ───────────────────────────────────────────

def test_fixture_passes_both_citation_gates():
    assert rv.validate_v2(CITATIONS, "report") == []
    sources = vp.sources_for(CITATIONS)
    assert vp.gate_antifabrication(BODY, sources) == []
    assert vp.gate_coverage(BODY, sources) == []


def test_unregistered_owner_family_fails():
    bad_url = NEGATIVE["unregistered_owner_family"]["url"]
    assert vp.resolve(bad_url) is None
    bad = BODY.replace("https://agentii.ai/v/CHEMBL998/med1/page1", bad_url, 1)
    problems = vp.gate_antifabrication(bad, vp.sources_for(CITATIONS))
    assert any("does not resolve" in p for p in problems)


def test_unbacked_non_ticker_url_fails():
    bad_url = NEGATIVE["unbacked_non_ticker_url"]["url"]
    bad = BODY.replace("https://agentii.ai/v/CHEMBL998/med1/page1", bad_url, 1)
    problems = vp.gate_antifabrication(bad, vp.sources_for(CITATIONS))
    assert any("not backed by any source file" in p for p in problems)


def test_ticker_rewritten_link_fails():
    bad_url = NEGATIVE["ticker_rewritten_link"]["url"]
    bad = BODY.replace("https://agentii.ai/v/CHEMBL998/med1/page1", bad_url, 1)
    problems = vp.gate_antifabrication(bad, vp.sources_for(CITATIONS))
    assert problems


def test_legacy_short_form_fails():
    short = NEGATIVE["short_form"]["url"]
    bad = BODY.replace("https://agentii.ai/v/NVDA/sec101/4", short, 1)
    problems = vp.gate_antifabrication(bad, vp.sources_for(CITATIONS))
    assert any("short form" in p for p in problems)


# ── pack: report/sources.json ───────────────────────────────────────────────

def test_pack_emits_sources_json_with_verbatim_urls(tmp_path):
    thesis = _copy(tmp_path)
    (thesis / "report" / "sources.json").unlink(missing_ok=True)
    sr.pack(thesis)
    doc = json.loads((thesis / "report" / "sources.json").read_text(encoding="utf-8"))
    assert doc["citation_family_version"] == vp.families_version()
    classes = {s["view_page_class"] for s in doc["used_surfaces"]}
    assert {"document", "drug_knowledge_card", "universe_snapshot"} <= classes
    assert None in classes  # a surface with no view page carries a null class
    urls = {v["url"] for v in doc["view_pages"]}
    assert "https://agentii.ai/v/CHEMBL998/med1/page1" in urls
    med = next(v for v in doc["view_pages"] if v["citation_id"] == "med1")
    assert med["class"] == "drug_knowledge_card"
    assert med["label"] == "drug card CHEMBL998 p1"


# ── citation-coverage gate ──────────────────────────────────────────────────

def test_coverage_gate_fails_a_used_surface_with_zero_links():
    bad = BODY.replace("https://agentii.ai/v/CHEMBL998/med1/page1",
                       "https://agentii.ai/v/NVDA/sec101/4", 1)
    problems = vp.gate_coverage(bad, vp.sources_for(CITATIONS))
    assert any("drug_knowledge" in p and "drug_knowledge_card" in p
               for p in problems)


def test_exhibit_source_without_view_page_link_is_refused():
    bad = BODY.replace(
        'data-exhibit-source="Latest 10-K; https://agentii.ai/v/NVDA/sec101/4"',
        'data-exhibit-source="Latest 10-K"', 1)
    problems = vp.gate_coverage(bad, vp.sources_for(CITATIONS))
    assert any("exhibit 1 source line" in p for p in problems)


# ── view-pages gate + appendix ──────────────────────────────────────────────

def test_appendix_lists_distinct_body_links_grouped_by_class(tmp_path):
    thesis = _copy(tmp_path)
    path, _shash, degraded = rv.assemble_v2(thesis)
    assert degraded is False
    html = path.read_text(encoding="utf-8")
    m = re.search(r'<section\b[^>]*class="[^"]*\bview-pages\b[^"]*"[^>]*>.*?</section>',
                  html, re.S)
    assert m, "assembled report has no View pages / Sources appendix"
    section = m.group(0)
    body_urls = set(vp.find_urls(BODY))
    assert set(vp.find_urls(section)) == body_urls
    for klass in ("document", "drug_knowledge_card", "universe_snapshot"):
        assert f'data-class="{klass}"' in section
    assert "View pages / Sources" in section
    # immediately before the disclaimer; the disclaimer stays the final page
    assert html.count("data-report-page=") >= 8
    tail = html.split(section, 1)[1].lstrip()
    assert tail.startswith("<section"), "appendix must sit directly before a page"
    assert "disclaimer" in tail[:400]


def test_view_pages_gate_passes_on_assembled_fixture(tmp_path):
    thesis = _copy(tmp_path)
    path, _shash, _degraded = rv.assemble_v2(thesis)
    html = path.read_text(encoding="utf-8")
    assert vp.gate_view_pages(html, BODY, vp.sources_for(thesis)) == []


def test_appendix_rejects_a_hand_authored_body_absent_entry(tmp_path):
    thesis = _copy(tmp_path)
    path, _shash, _degraded = rv.assemble_v2(thesis)
    html = path.read_text(encoding="utf-8")
    m = re.search(r'<section\b[^>]*class="[^"]*\bview-pages\b[^"]*"[^>]*>.*?</section>',
                  html, re.S)
    assert m
    section = m.group(0).replace(
        "</ul></div>",
        '<li><a href="https://agentii.ai/v/NVDA/sec999/1">sec999 p1</a></li></ul></div>', 1)
    tampered = html.replace(m.group(0), section, 1)
    problems = vp.gate_view_pages(tampered, BODY, vp.sources_for(thesis))
    assert any("absent from the body" in p for p in problems)


def test_manifest_records_view_page_citations(tmp_path):
    thesis = _copy(tmp_path)
    rv.assemble_v2(thesis)
    check_deck.assemble_deck(thesis)
    rm = json.loads((thesis / "report" / "manifest.json").read_text(encoding="utf-8"))
    dm = json.loads((thesis / "deck" / "manifest.json").read_text(encoding="utf-8"))
    for m in (rm, dm):
        block = m["view_page_citations"]
        assert block["count"] == len(vp.find_urls(BODY if m is rm else DECK))
        assert "document" in block["classes"]
        assert block["family_table_version"] == vp.families_version()


# ── deck parity ─────────────────────────────────────────────────────────────

def test_deck_gate_requires_view_page_links_in_exhibit_source_line():
    plan = check_deck.load_plan(CITATIONS)
    sources = vp.sources_for(CITATIONS)
    assert check_deck.gate_deck_citations(DECK, plan, sources) == []
    bad = DECK.replace(
        "Source: NVDA FY2026 10-K (https://agentii.ai/v/NVDA/sec101/4). "
        "Units: USD; % of revenue.",
        "Source: NVDA FY2026 10-K. Units: USD; % of revenue.", 1)
    problems = check_deck.gate_deck_citations(bad, plan, sources)
    assert any("slide 4" in p for p in problems)


def test_deck_assembles_sources_appendix_slide(tmp_path):
    thesis = _copy(tmp_path)
    path = check_deck.assemble_deck(thesis)
    html = path.read_text(encoding="utf-8")
    assert 'data-view-pages="view-pages"' in html
    slides = [int(n) for n in re.findall(r'data-slide="(\d+)"', html)]
    assert slides == list(range(1, len(slides) + 1))
    # the appendix slide is immediately before the disclaimer slide
    m = re.search(r'<section\b[^>]*data-view-pages="view-pages".*?</section>',
                  html, re.S)
    assert m
    after = html.split(m.group(0), 1)[1].lstrip()
    assert after.startswith("<section") and "disclaimer" in after[:300]
    manifest = json.loads((thesis / "deck" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["slide_count"] == len(slides)
    assert "drug_knowledge_card" in manifest["view_page_citations"]["classes"]
