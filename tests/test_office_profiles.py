"""Vertical profile rules (FR-160–FR-171)."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from office import office_profiles
from office.paths import UsageError

pytestmark = pytest.mark.office


def _profile(pid: str = "demo", tier: str = "V0") -> dict:
    return {
        "id": pid,
        "display_name": pid.replace("-", " ").title(),
        "profile_version": "1.0.0",
        "tier": tier,
        "current_output": "Markdown report",
        "office_need": "both",
        "use_scenarios": ["Build a model for an IC"],
        "output_profile": {
            "formats": ["xlsx", "pptx"],
            "model_kinds": ["dcf"],
            "deck_kinds": ["pitch-deck"],
            "data_surfaces": ["sec-filings"],
            "templates": ["house-3statement"],
            "gates": ["numeric-provenance", "checks-tie"],
            "companion_summary": "summary.md",
            "degraded_fallback": "markdown tables",
        },
        "office_enabled": False,
        "migration_checklist": [{"item": "pilot", "status": "pending"}],
        "updated_at": "2026-11-23T00:00:00Z",
    }


def _write(root, profiles):
    root.mkdir(parents=True, exist_ok=True)
    (root / "index.yaml").write_text(
        yaml.safe_dump(
            {
                "registry_version": "1.0",
                "profiles": [
                    {"id": p["id"], "tier": p["tier"], "office_enabled": p["office_enabled"]}
                    for p in profiles
                ],
            }
        ),
        encoding="utf-8",
    )
    for profile in profiles:
        (root / f"{profile['id']}.yaml").write_text(yaml.safe_dump(profile), encoding="utf-8")


@pytest.fixture
def profile_home(tmp_path, monkeypatch):
    root = tmp_path / "office-profiles"
    monkeypatch.setenv("AGENTII_OFFICE_PROFILES", str(root))
    monkeypatch.setattr(office_profiles, "EXPECTED_VERTICALS", 2)
    return root


def test_valid_profiles_pass(profile_home):
    _write(profile_home, [_profile("alpha", "V0"), _profile("beta", "V1")])
    result = office_profiles.validate_all()
    assert result["ok"] is True, result["errors"]
    assert result["profiles"] == 2


def test_duplicate_ids_rejected(profile_home):
    first = _profile("alpha", "V0")
    second = _profile("alpha", "V1")
    _write(profile_home, [first])
    (profile_home / "beta.yaml").write_text(yaml.safe_dump(second), encoding="utf-8")
    result = office_profiles.validate_all()
    assert any("duplicate profile id" in error for error in result["errors"])


def test_missing_output_profile_rejected(profile_home):
    profile = _profile("alpha")
    del profile["output_profile"]
    _write(profile_home, [profile])
    with pytest.raises(UsageError, match="schema violation"):
        office_profiles.load_profile(profile_home / "alpha.yaml")


def test_v0_requires_a_model_kind(profile_home):
    profile = _profile("alpha")
    profile["output_profile"]["model_kinds"] = []
    _write(profile_home, [profile, _profile("beta")])
    result = office_profiles.validate_all()
    assert any("model kind" in error for error in result["errors"])


def test_empty_templates_is_a_schema_violation(profile_home):
    profile = _profile("alpha")
    profile["output_profile"]["templates"] = []
    _write(profile_home, [profile])
    with pytest.raises(UsageError, match="schema violation"):
        office_profiles.load_profile(profile_home / "alpha.yaml")


def test_office_enabled_with_pending_items_is_rejected_in_index(profile_home):
    profile = _profile("alpha")
    profile["office_enabled"] = True
    _write(profile_home, [profile, _profile("beta")])
    result = office_profiles.validate_all()
    assert any("pending migration" in error for error in result["errors"])


def test_enabled_with_pending_migration_is_rejected(profile_home):
    profile = _profile("alpha")
    profile["office_enabled"] = True
    findings = office_profiles.enabled_findings(profile)
    assert any("pending migration" in finding for finding in findings)


def test_meta_profile_cannot_be_enabled(profile_home):
    profile = _profile("scenarios", "meta")
    profile["office_need"] = "none"
    probe = copy.deepcopy(profile)
    probe["office_enabled"] = True
    findings = office_profiles._tier_findings(probe)
    assert any("cannot be office-enabled" in finding for finding in findings)


def test_index_tier_mismatch(profile_home):
    _write(profile_home, [_profile("alpha"), _profile("beta")])
    index = yaml.safe_load((profile_home / "index.yaml").read_text(encoding="utf-8"))
    index["profiles"][0]["tier"] = "V3"
    (profile_home / "index.yaml").write_text(yaml.safe_dump(index), encoding="utf-8")
    result = office_profiles.validate_all()
    assert any("index tier" in error for error in result["errors"])


def test_unknown_vertical_status_raises(profile_home):
    _write(profile_home, [_profile("alpha"), _profile("beta")])
    with pytest.raises(UsageError, match="unknown vertical"):
        office_profiles.status("nope")


# --- The real kit inventory: 14 verticals / 81 skills ---------------------


def test_all_14_real_profiles_validate():
    result = office_profiles.validate_all()
    assert result["ok"] is True, result["errors"]
    assert result["profiles"] == 14
    assert result["tiers"] == {"V0": 1, "V1": 5, "V2": 4, "V3": 3, "meta": 1}


def test_real_index_matches_and_enabled_only_after_pilots():
    index = office_profiles.load_index()
    rows = index["profiles"]
    assert len(rows) == 14
    enabled = {row["id"] for row in rows if row["office_enabled"]}
    assert enabled == {
        "models-and-pitches",
        "quantitative-analysis",
        "industry-analysis",
        "business-intelligence",
        "equity-research-core",
        "bio-pharm",
    }
    tiers = {row["id"]: row["tier"] for row in rows}
    assert tiers["models-and-pitches"] == "V0"
    assert tiers["scenarios"] == "meta"


def test_every_real_profile_has_scenarios_and_formats():
    for path, profile in office_profiles.load_all():
        assert profile["use_scenarios"], path.name
        output = profile["output_profile"]
        if profile["tier"] == "meta":
            assert profile["office_need"] == "none"
        else:
            assert output["formats"], path.name
            assert output["companion_summary"] and output["degraded_fallback"]


def test_office_enabled_true_still_rejected_for_real_profiles(monkeypatch):
    original = office_profiles.load_all()
    patched = []
    for path, profile in original:
        clone = copy.deepcopy(profile)
        if clone["id"] == "models-and-pitches":
            clone["office_enabled"] = True
            clone["migration_checklist"] = [{"item": "pilot", "status": "pending"}]
        patched.append((path, clone))
    monkeypatch.setattr(office_profiles, "load_all", lambda: patched)
    result = office_profiles.validate_all()
    assert any("pending migration" in error for error in result["errors"])


def test_no_office_formatting_code_in_vertical_skills():
    import json
    from pathlib import Path

    kit = Path(__file__).resolve().parents[1]
    root = kit / "plugins" / "vertical-plugins"
    forbidden = ("import openpyxl", "from openpyxl", "from pptx import", "import pptx", "python-pptx that creates")
    offenders = []
    for path in root.rglob("SKILL.md"):
        if "office-profiles" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            if token in text:
                offenders.append(f"{path.relative_to(kit)}: {token}")
    assert offenders == [], offenders


def test_vertical_pilots_are_vertical_specific():
    """Each enabled vertical's pilots carry that vertical's own content (H1)."""
    import openpyxl
    from pptx import Presentation

    kit = Path(__file__).resolve().parents[1]
    pilots = kit / "tests" / "fixtures" / "office" / "pilots"
    decks = {
        "models-and-pitches-pitch-deck.pptx": ("Investment Case", ["Revenue", "EBITDA"]),
        "industry-analysis-deck.pptx": ("Industrials", ["Peer", "EV/EBITDA"]),
        "business-intelligence-deck.pptx": ("Operating KPI", ["ARR", "NRR"]),
        "equity-research-core-deck.pptx": ("Earnings Preview", ["EPS", "Consensus"]),
        "bio-pharm-deck.pptx": ("Catalyst", ["Catalyst", "Phase"]),
    }
    cover_titles = set()
    for filename, (title_token, keywords) in decks.items():
        presentation = Presentation(str(pilots / filename))
        titles = [slide.shapes.title.text for slide in presentation.slides if slide.shapes.title is not None]
        assert title_token in titles[0], (filename, titles[0])
        cover_titles.add(titles[0])
        cells = []
        for slide in presentation.slides:
            for shape in slide.shapes:
                if getattr(shape, "has_table", False) and shape.has_table:
                    cells.extend(cell.text for row in shape.table.rows for cell in row.cells)
        blob = " ".join(cells).lower()
        for keyword in keywords:
            assert keyword.lower() in blob, (filename, keyword)
    assert len(cover_titles) == 5, cover_titles

    workbook_checks = {
        "industry-analysis.xlsx": ("PeerBook", ["Peer A EV/EBITDA", "Median multiple"]),
        "business-intelligence.xlsx": ("KPI", ["ARR FY2026E", "Net revenue retention"]),
        "bio-pharm.xlsx": ("Catalysts", ["Q3 readout", "Pipeline assets"]),
    }
    workbook_titles = {}
    for filename, (sheet, labels) in workbook_checks.items():
        workbook = openpyxl.load_workbook(pilots / filename)
        workbook_titles[filename] = workbook["Cover"]["B1"].value
        column = [cell.value for cell in workbook[sheet]["A"] if cell.value]
        for label in labels:
            assert label in column, (filename, label)
        workbook.close()
    assert "Peer Benchmark" in workbook_titles["industry-analysis.xlsx"]
    assert "KPI" in workbook_titles["business-intelligence.xlsx"]
    assert "Catalyst" in workbook_titles["bio-pharm.xlsx"]
    assert len(set(workbook_titles.values())) == 3


def test_pilot_templates_are_declared_by_their_vertical():
    from office import manifest as mf

    kit = Path(__file__).resolve().parents[1]
    pilots = kit / "tests" / "fixtures" / "office" / "pilots"
    profiles = {profile["id"]: profile for _, profile in office_profiles.load_all()}
    pilots_by_vertical = {
        "models-and-pitches": ["models-and-pitches-3-statement.xlsx", "models-and-pitches-pitch-deck.pptx"],
        "quantitative-analysis": ["quantitative-analysis.xlsx"],
        "industry-analysis": ["industry-analysis.xlsx", "industry-analysis-deck.pptx"],
        "business-intelligence": ["business-intelligence.xlsx", "business-intelligence-deck.pptx"],
        "equity-research-core": ["equity-research-core.xlsx", "equity-research-core-deck.pptx"],
        "bio-pharm": ["bio-pharm.xlsx", "bio-pharm-deck.pptx"],
    }
    for vertical, artifacts in pilots_by_vertical.items():
        declared = set(profiles[vertical]["output_profile"]["templates"])
        for artifact in artifacts:
            manifest = mf.load_manifest(pilots / artifact)
            template = manifest["template"]["id"]
            assert template in declared, (vertical, artifact, template, sorted(declared))


def test_gate_v_verticals():
    import json
    from pathlib import Path

    kit = Path(__file__).resolve().parents[1]
    pilots = json.loads((kit / "tests" / "fixtures" / "office" / "pilots" / "gates.json").read_text(encoding="utf-8"))
    assert len(pilots) == 11
    assert all(record["ok"] and record["manifest_ok"] for record in pilots.values())
    enabled = {row["id"]: row["office_enabled"] for row in office_profiles.load_index()["profiles"]}
    assert sum(1 for value in enabled.values() if value) == 6
    for path, profile in office_profiles.load_all():
        if profile["tier"] in {"V2", "V3"} and profile["id"] != "scenarios":
            assert profile["migration_checklist"], profile["id"]
    record = {
        "gate": "V",
        "pilots": len(pilots),
        "all_pilots_pass": all(record["ok"] for record in pilots.values()),
        "enabled_verticals": sorted(pid for pid, value in enabled.items() if value),
        "profiles": 14,
    }
    out = kit / "tests" / "fixtures" / "office" / "gates" / "gate-v-verticals.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
