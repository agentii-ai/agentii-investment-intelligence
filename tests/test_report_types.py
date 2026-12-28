"""Spec 072 US1 — the report-type registry (T016/T017).

The registry is the first gate in the chain: no type, no report. These tests pin
the four v1 types, the loader's failure modes (unknown id lists the valid ids,
duplicate ids and bad semver refuse the registry), the executable surface checks
and the provenance stance (corpus-derived skeletons, owner-standard rules, no
quoted sell-side prose).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import report_types as rt  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"
TYPE_DIR = ROOT / "plugins" / "vertical-plugins" / "scenarios" / "report-types"


def test_registry_loads_seven_types():
    reg = rt.load_registry()
    assert reg["registry_version"] == "1.2.0"
    assert set(reg["types"]) == {"thematic", "tracker", "takeaways", "market_share",
                                 "company_lifecycle", "approval_forecast",
                                 "counter_consensus"}
    for type_def in reg["types"].values():
        assert rt._SEMVER.match(type_def["version"])
        assert type_def["chapter_skeleton"], "every type declares a skeleton"
        assert type_def["deck_variant"]["slide_budget"]["min"] >= 1


def test_unknown_type_lists_the_valid_ids():
    reg = rt.load_registry()
    with pytest.raises(rt.RegistryError) as exc:
        rt.get_type(reg, "nope")
    message = str(exc.value)
    for tid in ("thematic", "tracker", "takeaways", "market_share", "company_lifecycle",
                "approval_forecast", "counter_consensus"):
        assert tid in message


def test_duplicate_type_id_is_refused(tmp_path):
    index = tmp_path / "index.yaml"
    body = (TYPE_DIR / "thematic.yaml").read_text(encoding="utf-8")
    (tmp_path / "thematic.yaml").write_text(body, encoding="utf-8")
    index.write_text("registry_version: 1.0.0\ntypes: [thematic, thematic]\n",
                     encoding="utf-8")
    with pytest.raises(rt.RegistryError) as exc:
        rt.load_registry(tmp_path)
    assert "duplicate" in str(exc.value).lower()


def test_bad_semver_is_refused(tmp_path):
    index = tmp_path / "index.yaml"
    body = (TYPE_DIR / "takeaways.yaml").read_text(encoding="utf-8").replace(
        "version: 1.0.0", "version: v1")
    (tmp_path / "takeaways.yaml").write_text(body, encoding="utf-8")
    index.write_text("registry_version: 1.0.0\ntypes: [takeaways]\n", encoding="utf-8")
    with pytest.raises(rt.RegistryError):
        rt.load_registry(tmp_path)


def test_fixture_passes_every_declared_surface():
    reg = rt.load_registry()
    rt.check_surfaces(FIXTURE, rt.get_type(reg, "thematic"))


def test_surface_failure_names_the_surface(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    for p in (thesis / "_cross").glob("*.md"):
        p.unlink()
    reg = rt.load_registry()
    with pytest.raises(rt.SurfaceError) as exc:
        rt.check_surfaces(thesis, rt.get_type(reg, "thematic"))
    assert "cross_stock_synthesis" in str(exc.value)


PILOTS = ROOT / "tests" / "fixtures" / "072" / "pilots"


def test_folded_conclusion_is_one_string_not_characters(tmp_path):
    import synthesize_report as sr
    thesis = tmp_path / "thesis"
    art = thesis / "artifacts" / "AAA"
    art.mkdir(parents=True)
    (art / "a.md").write_text(
        "---\nticker: AAA\nkey_metrics:\n  revenue: '1'\n"
        "conclusions: >-\n  The mix implies margin holds, which argues for size.\n"
        "---\n\n# A\n", encoding="utf-8")
    metrics = sr.extract_metrics(thesis)
    assert metrics["tickers"]["AAA"]["conclusions"] == [
        "The mix implies margin holds, which argues for size."]


def test_takeaways_pilot_fixture_supplies_its_surfaces(tmp_path):
    import synthesize_report as sr
    thesis = tmp_path / "takeaways"
    shutil.copytree(PILOTS / "takeaways", thesis)
    sr.pack(thesis)
    reg = rt.load_registry()
    rt.check_surfaces(thesis, rt.get_type(reg, "takeaways"))


def test_tracker_pilot_fixture_records_the_missing_baseline():
    reg = rt.load_registry()
    with pytest.raises(rt.SurfaceError) as exc:
        rt.check_surfaces(PILOTS / "tracker", rt.get_type(reg, "tracker"))
    assert "prior_period_baseline" in str(exc.value)


def test_market_share_pilot_fixture_records_the_missing_series():
    reg = rt.load_registry()
    with pytest.raises(rt.SurfaceError) as exc:
        rt.check_surfaces(PILOTS / "market_share", rt.get_type(reg, "market_share"))
    assert "segment_share_data" in str(exc.value)


def test_every_type_carries_source_and_checklist():
    reg = rt.load_registry()
    for type_def in reg["types"].values():
        assert type_def["source"] in ("corpus-derived", "owner-standard")
        checklist = Path(type_def["authoring_checklist"])
        assert (ROOT / "plugins" / "vertical-plugins" / "scenarios" / "skills"
                / "agentii" / "report" / checklist).is_file() or \
               (ROOT / "plugins" / "vertical-plugins" / "scenarios" / "report-types"
                / checklist).is_file()


def test_no_quoted_sell_side_prose():
    """Provenance: type files describe METHOD, never quote a sell-side report."""
    for path in TYPE_DIR.glob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        assert "Morgan Stanley" not in text or "provenance" in text
        assert not any(q in text for q in ('"Buy"', '"Overweight"', '"Price target"'))
