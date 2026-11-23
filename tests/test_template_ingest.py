"""Template profiling for .pptx/.potx/.xlsx/.xltx (FR-022–FR-029, FR-070)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from office import template_ingest
from office.paths import GateError, UsageError

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
TEMPLATES = KIT / "templates" / "office"


def test_ingest_deck_template():
    profile = template_ingest.ingest_pptx(TEMPLATES / "decks" / "house-pitch-deck.pptx")
    assert profile["kind"] == "pptx"
    assert len(profile["layouts"]) >= 5
    assert profile["profile"]["layouts"]
    assert profile["slide_width"] > 0
    assert all("placeholders" in layout for layout in profile["layouts"])
    types = {entry["type"] for layout in profile["layouts"] for entry in layout["placeholders"]}
    assert types


def test_ingest_workbook_template():
    profile = template_ingest.ingest_xlsx(TEMPLATES / "models" / "house-3statement.xlsx")
    assert profile["kind"] == "xlsx"
    assert {"cover", "inputs", "checks", "sources", "audit"} <= set(profile["zones"])
    assert "ModelVersion" in profile["named_ranges"]
    assert profile["wiring_notes"]
    assert any(sheet["name"] == "Checks" for sheet in profile["sheets"])


def test_ingest_checks_and_thresholds():
    profile = template_ingest.ingest_xlsx(TEMPLATES / "models" / "house-dcf.xlsx")
    assert profile["checks"] == [] or all("id" in check for check in profile["checks"])
    assert profile["thresholds"] == []


def test_potx_and_xltx_extensions(tmp_path):
    potx = tmp_path / "brand.potx"
    shutil.copyfile(TEMPLATES / "decks" / "house-ic-deck.pptx", potx)
    xltx = tmp_path / "brand.xltx"
    shutil.copyfile(TEMPLATES / "models" / "house-comps.xlsx", xltx)
    assert template_ingest.ingest_template(potx)["kind"] == "pptx"
    assert template_ingest.ingest_template(xltx)["kind"] == "xlsx"


def test_mismatched_kind_refused(tmp_path):
    with pytest.raises(UsageError, match="expected pptx"):
        template_ingest.ingest_template(TEMPLATES / "models" / "house-comps.xlsx", kind="pptx")


def test_unreadable_template_refused(tmp_path):
    broken = tmp_path / "broken.pptx"
    broken.write_bytes(b"not a zip")
    with pytest.raises(GateError, match="not a readable"):
        template_ingest.ingest_pptx(broken)


def test_unprofiled_extension_refused(tmp_path):
    path = tmp_path / "template.doc"
    path.write_bytes(b"x")
    with pytest.raises(UsageError, match="unsupported template"):
        template_ingest.ingest_template(path)


def test_preserved_formulas_counted():
    profile = template_ingest.ingest_xlsx(TEMPLATES / "models" / "house-3statement.xlsx")
    assert profile["formula_count"] >= 0
