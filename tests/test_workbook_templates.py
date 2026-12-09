"""Workbook model templates are instantiated, versioned and authoritative (T193)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import openpyxl
import pytest
import yaml

from office import manifest as mf, template_model, template_registry, xlsx_build
from office.paths import GateError

pytestmark = pytest.mark.office

WORKBOOKS = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks"


def _spec() -> dict:
    return json.loads((WORKBOOKS / "3-statement.json").read_text(encoding="utf-8"))


def test_missing_core_formula_is_injected_from_the_template(tmp_path):
    spec = _spec()
    spec["formula_cells"] = [
        cell for cell in spec["formula_cells"] if cell["cell_ref"] != "Model!$B$3"
    ]
    spec_path = tmp_path / "model.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")

    result = xlsx_build.build_workbook(spec_path=spec_path, out_path=tmp_path / "model.xlsx")
    workbook = openpyxl.load_workbook(result["artifact"])
    assert workbook["Model"]["B3"].value == "=Inputs!$B$2*(1+Inputs!$B$3)"
    workbook.close()

    manifest = mf.load_manifest(Path(result["artifact"]))
    assert manifest["template"]["ingested"] is True
    assert manifest["template"]["injected_formulas"] >= 1
    assert manifest["template"]["skipped_formulas"] == []


CONTRACT_FIXTURES = [
    ("3-statement", "house-3statement"),
    ("comps", "house-comps"),
    ("dcf", "house-dcf"),
    ("lbo", "house-lbo"),
    ("sotp", "house-sotp"),
    ("value-bridge", "house-value-bridge"),
    ("statement-export", "house-statement-export"),
    ("scenario-sensitivity", "house-scenario"),
    ("industry-peer", "vertical-industry-peer"),
    ("bi-kpi", "vertical-bi-kpi"),
    ("bio-pharm-catalyst", "vertical-bio-pharm-catalyst"),
]

VERTICAL_CONTRACTS = [
    ("industry-peer", "vertical-industry-peer"),
    ("bi-kpi", "vertical-bi-kpi"),
    ("bio-pharm-catalyst", "vertical-bio-pharm-catalyst"),
]


@pytest.mark.parametrize("fixture,template_id", CONTRACT_FIXTURES)
def test_each_contract_injects_a_missing_core_formula(fixture, template_id):
    spec = json.loads((WORKBOOKS / f"{fixture}.json").read_text(encoding="utf-8"))
    entry = template_registry.TemplateRegistry.load().resolve(template_id)
    contract = template_model.load_contract(spec["model_kind"], template_id)
    core = contract["core_formula_cells"][0]
    key = str(core["cell_ref"]).replace("$", "")
    spec["formula_cells"] = [
        cell for cell in spec["formula_cells"] if str(cell["cell_ref"]).replace("$", "") != key
    ]
    merged = template_model.apply_contract(spec, entry)
    assert merged["template_skipped_formulas"] == []
    assert merged["template_injected_formulas"] >= 1
    assert any(str(cell["cell_ref"]).replace("$", "") == key for cell in merged["formula_cells"])


def test_value_bridge_ties_binds_and_charts(tmp_path):
    import zipfile

    result = xlsx_build.build_workbook(
        spec_path=WORKBOOKS / "value-bridge.json",
        out_path=tmp_path / "value-bridge.xlsx",
    )
    workbook = openpyxl.load_workbook(result["artifact"], data_only=False)
    bridge = workbook["Bridge"]
    assert bridge["B6"].value == "=SUM(Bridge!$B$2:Bridge!$B$5)"
    assert bridge["B7"].value == "=Bridge!$B$6/Bridge!$B$2-1"
    assert bridge["B8"].value == "=(Bridge!$B$6/Bridge!$B$2)^(1/Inputs!$B$6)-1"
    assert {"target_price", "bridge_upside", "bridge_irr"} <= set(workbook.defined_names.keys())
    workbook.close()

    with zipfile.ZipFile(result["artifact"]) as archive:
        charts = [name for name in archive.namelist()
                  if name.startswith("ppt/charts/") or name.startswith("xl/charts/chart")]
        assert charts
        payload = b"".join(archive.read(name) for name in charts)
        assert b"barChart" in payload
        assert b"stacked" in payload
        assert b"Chart Data (waterfall)" in payload

    manifest = mf.load_manifest(Path(result["artifact"]))
    gates = {gate["id"]: gate["status"] for gate in manifest["gates"]}
    assert gates["checks-tie"] == "pass"
    assert gates["chart"] == "pass"


@pytest.mark.parametrize("fixture,template_id", VERTICAL_CONTRACTS)
def test_vertical_contract_covers_every_formula_sheet(fixture, template_id):
    spec = json.loads((WORKBOOKS / f"{fixture}.json").read_text(encoding="utf-8"))
    assert (spec.get("template") or {}).get("id") == template_id
    entry = template_registry.TemplateRegistry.load().resolve(template_id)
    merged = template_model.apply_contract(spec, entry)
    assert merged["template_skipped_formulas"] == []

    contract = template_model.load_contract(spec["model_kind"], template_id)
    refs = {str(cell["cell_ref"]).replace("$", "") for cell in merged["formula_cells"]}
    missing = [
        cell["cell_ref"]
        for cell in contract["core_formula_cells"]
        if str(cell["cell_ref"]).replace("$", "") not in refs
    ]
    assert missing == []


def test_every_template_skeleton_matches_its_yaml_contract():
    from office import template_registry
    from office.paths import kit_root

    root = kit_root()
    registry = template_registry.TemplateRegistry.load()
    contracts = sorted((root / template_model.MODEL_TEMPLATE_DIR).glob("*.yaml"))
    assert contracts
    for contract_path in contracts:
        contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
        if not contract.get("id") or not contract.get("version"):
            continue
        entry = registry.resolve(str(contract["id"]), str(contract["version"]))
        skeleton = openpyxl.load_workbook(root / entry.path)
        try:
            assert set(contract.get("sheets") or []) <= set(skeleton.sheetnames), entry.id
            for cell in contract.get("core_formula_cells") or []:
                sheet_name = str(cell["cell_ref"]).split("!", 1)[0].strip("'")
                address = str(cell["cell_ref"]).split("!", 1)[1].replace("$", "")
                assert skeleton[sheet_name][address].value == cell["formula"], (
                    entry.id,
                    cell["cell_ref"],
                )
        finally:
            skeleton.close()


def test_contract_version_must_match_the_registry(monkeypatch, tmp_path):
    original = template_model.load_contract

    def wrong_version(kind: str, template_id: str | None = None) -> dict:
        contract = original(kind, template_id)
        contract = dict(contract)
        contract["version"] = "9.9.9"
        return contract

    monkeypatch.setattr(template_model, "load_contract", wrong_version)
    with pytest.raises(GateError, match="contract version mismatch"):
        xlsx_build.build_workbook(
            spec_path=WORKBOOKS / "3-statement.json",
            out_path=tmp_path / "model.xlsx",
        )


def test_template_formula_override_needs_version_and_reason(tmp_path):
    spec = _spec()
    target = next(cell for cell in spec["formula_cells"] if cell["cell_ref"] == "Model!$B$3")
    target["formula"] = "=Inputs!$B$2*2"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(GateError, match="template formula override"):
        xlsx_build.build_workbook(spec_path=bad, out_path=tmp_path / "bad.xlsx")

    allowed = copy.deepcopy(spec)
    allowed["template_overrides"] = [
        {
            "cell_ref": "Model!$B$3",
            "template_version": "1.0.0",
            "reason": "analyst supplied a tested growth override",
        }
    ]
    good = tmp_path / "good.json"
    good.write_text(json.dumps(allowed), encoding="utf-8")
    result = xlsx_build.build_workbook(spec_path=good, out_path=tmp_path / "good.xlsx")
    workbook = openpyxl.load_workbook(result["artifact"])
    assert workbook["Model"]["B3"].value == "=Inputs!$B$2*2"
    workbook.close()
