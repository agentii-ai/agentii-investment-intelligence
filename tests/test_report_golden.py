"""Spec 072 US6 — end-to-end regeneration of the committed fixture (T058).

CI regenerates the fixture from source, gates both outputs, validates the
manifests against the schemas, and renders to PDF when Chrome/poppler exist. The
seven external reports under `$AGENTII_REPORT_WORKSPACES` are an acceptance
harness, never a CI dependency.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_deck  # noqa: E402
import render_report  # noqa: E402
import report_cli  # noqa: E402
import report_v2  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"
MANIFEST_SCHEMA = json.loads((ROOT / "contracts" / "report-manifest.schema.json")
                             .read_text(encoding="utf-8"))
HAVE_CHROME = render_report.chrome_bin().is_file()
HAVE_POPPLER = bool(shutil.which("pdfinfo") and shutil.which("pdftoppm"))


@pytest.fixture(scope="module")
def regenerated():
    report_path, shash, degraded = report_v2.assemble_v2(FIXTURE)
    deck_path = check_deck.assemble_deck(FIXTURE)
    return report_path, deck_path, shash, degraded


def test_report_regenerates_clean(regenerated):
    report_path, _deck, _shash, degraded = regenerated
    assert report_path.is_file()
    assert degraded is False
    html = report_path.read_text(encoding="utf-8")
    pages = len(re.findall(r'data-report-page="\d+"', html))
    assert pages >= 8, "cover + contents + 6 chapters + disclaimer"
    assert re.search(r'class="[^"]*\bcover\b[^"]*"', html)
    assert "STORY IN NUMBERS" in html  # FR-045 running head names the chapter


def test_manifest_exhibit_count_counts_exhibits_not_attributes(regenerated):
    manifest = json.loads((FIXTURE / "report" / "manifest.json")
                          .read_text(encoding="utf-8"))
    body = (FIXTURE / "report" / "body.html").read_text(encoding="utf-8")
    actual = len(re.findall(r'<(?:figure|table)\b[^>]*\bdata-exhibit(?:\s|=|>)',
                            body, re.I))
    assert manifest["exhibit_count"] == actual


def test_deck_regenerates_clean(regenerated):
    _report, deck_path, _shash, _degraded = regenerated
    html = deck_path.read_text(encoding="utf-8")
    assert len(re.findall(r'<section class="slide', html)) == 13


@pytest.mark.parametrize("path", ["report/manifest.json", "deck/manifest.json"])
def test_manifest_conforms_to_schema(path):
    manifest = json.loads((FIXTURE / path).read_text(encoding="utf-8"))
    Draft202012Validator(MANIFEST_SCHEMA).validate(manifest)


@pytest.mark.skipif(not (HAVE_CHROME and HAVE_POPPLER),
                    reason="Chrome + poppler are required for the render check")
def test_report_renders_as_letter_pdf(regenerated, tmp_path):
    pdf = tmp_path / "report.pdf"
    manifest = render_report.render(FIXTURE, out=tmp_path / "png", keep_pdf=True,
                                    verify=True, pdf_out=pdf)
    import subprocess
    info = subprocess.run(["pdfinfo", str(pdf)],
                          capture_output=True, text=True, check=True).stdout
    assert re.search(r"^Pages:\s+(\d+)", info, re.M).group(1) == \
        str(manifest["page_count"])
    size = re.search(r"^Page size:\s+([\d.]+)\s+x\s+([\d.]+)\s+pts", info, re.M)
    assert abs(float(size.group(1)) - 612) <= 1
    assert abs(float(size.group(2)) - 792) <= 1


@pytest.mark.skipif(not (HAVE_CHROME and HAVE_POPPLER),
                    reason="Chrome + poppler are required for the render check")
@pytest.mark.skipif(not HAVE_CHROME, reason="Chrome is required for render")
def test_render_clears_stale_page_pngs(regenerated, tmp_path):
    out = tmp_path / "png"
    out.mkdir()
    stale = out / "page-99.png"
    stale.write_bytes(b"stale")
    render_report.render(FIXTURE, out=out)
    assert not stale.exists()


def test_deck_renders_as_sixteen_by_nine_pdf(regenerated, tmp_path):
    pdf = tmp_path / "deck.pdf"
    manifest = render_report.render_deck(FIXTURE, out=tmp_path / "png",
                                         keep_pdf=True, verify=True, pdf_out=pdf)
    import subprocess
    info = subprocess.run(["pdfinfo", str(pdf)],
                          capture_output=True, text=True, check=True).stdout
    assert re.search(r"^Pages:\s+(\d+)", info, re.M).group(1) == "13"
    assert re.search(r"^Page size:\s+720\s+x\s+40[45]", info, re.M)
    assert manifest["slide_count"] == 13


def test_cli_reproduces_both_outputs():
    assert report_cli._validate(FIXTURE, "both") == 0
    assert report_cli._assemble(FIXTURE, "both", None) == 0


@pytest.mark.skipif(not os.environ.get("AGENTII_REPORT_WORKSPACES"),
                    reason="acceptance harness: set AGENTII_REPORT_WORKSPACES")
def test_external_workspaces_regenerate():
    for raw in os.environ["AGENTII_REPORT_WORKSPACES"].split(os.pathsep):
        thesis = Path(raw)
        if not thesis.is_dir():
            pytest.skip(f"workspace not present: {thesis}")
        problems = report_v2.validate_v2(thesis)
        assert problems == [], f"{thesis}: {problems}"
