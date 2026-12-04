"""Real skill invocations through the CLI: model → charts → deck.

These tests run `scripts/office_cli.py` exactly as the vertical skills do, with a
workspace root and workspace-relative paths, and verify the delivered artifacts,
manifests and the model→deck handoff (including chart values from a just-built model).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import openpyxl
import pytest

pytestmark = [pytest.mark.office, pytest.mark.acceptance]

KIT = Path(__file__).resolve().parents[1]
CLI = KIT / "scripts" / "office_cli.py"
WORKBOOKS = KIT / "tests" / "fixtures" / "office" / "workbooks"
PLANS = KIT / "tests" / "fixtures" / "office" / "slide-plans"


def _run(workspace: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["AGENTII_WORKSPACE_ROOT"] = str(workspace)
    env["AGENTII_BENCHMARK_ROOT"] = str(KIT / "benchmarks" / "073")
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=str(KIT),
        env=env,
        capture_output=True,
        text=True,
    )


def _payload(result: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"stdout": result.stdout, "stderr": result.stderr}


def _copy_spec(workspace: Path, name: str) -> str:
    source = WORKBOOKS / f"{name}.json"
    target = workspace / "specs" / f"{name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return f"specs/{name}.json"


def _deck_spec() -> dict:
    layouts = {name: {"master": "house"} for name in
               ["title", "executive-summary", "section", "content", "appendix", "disclaimer"]}
    return {
        "spec_version": "2.0",
        "deck_type": "pitch-deck",
        "title": "Skill integration — Sample Co",
        "subtitle": "Built from the 3-statement model",
        "primary_ticker": "SMPL",
        "as_of_date": "2026-06-30",
        "as_of_cutoff": "2026-06-30",
        "template": {"id": "house-pitch-deck", "version": "1.0.0"},
        "theme_mode": "default",
        "design_token_version": "1.2.0",
        "slide_size": {"width_in": 13.333, "height_in": 7.5, "width_pt": 960, "height_pt": 540, "scale": 1.333333},
        "slide_layouts": layouts,
        "sections": [{"id": "case", "conclusion": "Revenue grows from 500 to 540 in the base case", "pillar_ref": "Growth"}],
        "slides": [
            {"slide_index": 1, "kind": "cover", "layout_name": "title", "title": "Sample Co — Skill integration",
             "message": "Model to deck in one kernel", "exemption": "cover"},
            {"slide_index": 2, "kind": "divider", "layout_name": "section", "title": "Investment case",
             "message": "The base case compounds revenue", "section": "case"},
            {"slide_index": 3, "kind": "content", "layout_name": "content",
             "title": "Revenue grows 8% to 540 in FY2026E",
             "message": "Revenue grows 8% to 540 in FY2026E", "section": "case",
             "exhibit_ref": "Exhibit 1 — Revenue build",
             "chart_ids": ["c-rev"], "table_ids": [], "binding_refs": ["b-rev"],
             "source_footer": "SMPL 10-K FY2025; Agentii model",
             "trace_refs": ["Model!B3"]},
            {"slide_index": 4, "kind": "appendix", "layout_name": "appendix", "title": "Appendix — Model map",
             "message": "Revenue is a live formula driven by growth.", "exemption": "appendix"},
            {"slide_index": 5, "kind": "disclaimer", "layout_name": "disclaimer", "title": "Important information",
             "message": "For discussion only. Not investment advice.", "exemption": "disclaimer"},
        ],
        "bindings": [{
            "id": "b-rev", "slide_index": 3, "object_id": "c-rev",
            "target": {"kind": "cell", "workbook_path": "outputs/model.xlsx", "sheet": "Model", "ref": "B3"},
            "expected_value": 540.0,
        }],
        "charts": [{
            "id": "c-rev", "chart_type": "line", "data_ref": "'Model'!$B$2:$B$3",
            "title": "Revenue grows to 540", "x_axis_label": "Fiscal year", "y_axis_label": "USD millions",
            "series": [{"name": "Revenue", "ref": "'Model'!$B$2:$B$3"}], "native": True,
            "position": {"x": 0.6, "y": 2.35, "w": 12.1, "h": 4.2},
        }],
        "tables": [],
        "source_footers": [{"slide_index": 3, "citation": "SMPL 10-K FY2025; Agentii model"}],
        "speaker_notes": [{"slide_index": 3, "text": "Lead with the revenue build.", "trace_refs": ["Model!B3"]}],
    }


def test_three_statement_skill_builds_a_real_workbook(tmp_path):
    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, "3-statement")
    result = _run(workspace, "build-xlsx", "--spec", spec, "--out", "outputs/model.xlsx", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    payload = _payload(result)
    assert payload["ok"] is True
    artifact = workspace / "outputs" / "model.xlsx"
    assert artifact.is_file()
    workbook = openpyxl.load_workbook(artifact)
    assert workbook["Model"]["B3"].value == "=Inputs!$B$2*(1+Inputs!$B$3)"
    workbook.close()
    verified = _run(workspace, "manifest", "verify", "--path", "outputs/model.xlsx", "--json")
    assert verified.returncode == 0, verified.stdout + verified.stderr


def test_dcf_skill_builds_native_charts(tmp_path):
    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, "dcf")
    result = _run(workspace, "build-xlsx", "--spec", spec, "--out", "outputs/dcf.xlsx", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    with zipfile.ZipFile(workspace / "outputs" / "dcf.xlsx") as archive:
        charts = [name for name in archive.namelist() if name.startswith("xl/charts/chart") and name.endswith(".xml")]
    assert len(charts) == 6


def test_audit_skill_reads_the_delivered_workbook(tmp_path):
    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, "3-statement")
    assert _run(workspace, "build-xlsx", "--spec", spec, "--out", "outputs/model.xlsx").returncode == 0
    result = _run(workspace, "audit-xlsx", "--path", "outputs/model.xlsx", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    assert _payload(result)["summary"]["critical"] == 0


def test_pitch_deck_skill_builds_from_a_just_built_model(tmp_path):
    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, "3-statement")
    assert _run(workspace, "build-xlsx", "--spec", spec, "--out", "outputs/model.xlsx").returncode == 0
    deck_path = workspace / "specs" / "deck.json"
    deck_path.write_text(json.dumps(_deck_spec()), encoding="utf-8")
    result = _run(
        workspace,
        "build-pptx",
        "--spec", "specs/deck.json",
        "--out", "outputs/deck.pptx",
        "--model", "outputs/model.xlsx",
        "--json",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    deck = workspace / "outputs" / "deck.pptx"
    assert deck.is_file()
    with zipfile.ZipFile(deck) as archive:
        assert archive.testzip() is None
        charts = [name for name in archive.namelist() if name.startswith("ppt/charts/chart")]
        assert charts
    verified = _run(workspace, "manifest", "verify", "--path", "outputs/deck.pptx", "--json")
    assert verified.returncode == 0, verified.stdout + verified.stderr


def test_update_skill_applies_a_single_cell_correction(tmp_path):
    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, "3-statement")
    assert _run(workspace, "build-xlsx", "--spec", spec, "--out", "outputs/model.xlsx").returncode == 0
    patch = workspace / "specs" / "patch.json"
    patch.write_text(json.dumps({"edits": [{"cell": "Inputs!B2", "value": 510.0}]}), encoding="utf-8")
    result = _run(
        workspace,
        "update-xlsx",
        "--path", "outputs/model.xlsx",
        "--patch", "specs/patch.json",
        "--out", "outputs/model-v2.xlsx",
        "--json",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    workbook = openpyxl.load_workbook(workspace / "outputs" / "model-v2.xlsx")
    assert workbook["Inputs"]["B2"].value == 510.0
    assert workbook["Model"]["B3"].value == "=Inputs!$B$2*(1+Inputs!$B$3)"
    workbook.close()


def test_refresh_skill_updates_deck_numbers_atomically(tmp_path):
    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, "3-statement")
    assert _run(workspace, "build-xlsx", "--spec", spec, "--out", "outputs/model.xlsx").returncode == 0
    deck_spec = _deck_spec()
    (workspace / "specs" / "deck.json").write_text(json.dumps(deck_spec), encoding="utf-8")
    assert _run(workspace, "build-pptx", "--spec", "specs/deck.json", "--out", "outputs/deck.pptx", "--model", "outputs/model.xlsx").returncode == 0
    mapping = workspace / "specs" / "mapping.json"
    mapping.write_text(
        json.dumps(
            {
                "changes": [
                    {"find": 540_000_000, "replace": 560_000_000},
                    {"find": 540, "replace": 560},
                    {"find": 8, "replace": 12},
                ]
            }
        ),
        encoding="utf-8",
    )
    preview = _run(
        workspace,
        "refresh-pptx",
        "--path", "outputs/deck.pptx",
        "--mapping", "specs/mapping.json",
        "--out", "outputs/deck-v2.pptx",
        "--json",
    )
    assert preview.returncode == 0
    assert _payload(preview)["applied"] is False
    applied = _run(
        workspace,
        "refresh-pptx",
        "--path", "outputs/deck.pptx",
        "--mapping", "specs/mapping.json",
        "--out", "outputs/deck-v2.pptx",
        "--approve",
        "--json",
    )
    assert applied.returncode == 0, applied.stdout + applied.stderr
    assert (workspace / "outputs" / "deck-v2.pptx").is_file()


def test_check_skill_reads_comments(tmp_path):
    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, "3-statement")
    assert _run(workspace, "build-xlsx", "--spec", spec, "--out", "outputs/model.xlsx").returncode == 0
    deck_spec = _deck_spec()
    (workspace / "specs" / "deck.json").write_text(json.dumps(deck_spec), encoding="utf-8")
    assert _run(workspace, "build-pptx", "--spec", "specs/deck.json", "--out", "outputs/deck.pptx", "--model", "outputs/model.xlsx").returncode == 0
    result = _run(workspace, "check-pptx", "--path", "outputs/deck.pptx", "--comments", "--render-dir", "outputs/render", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    payload = _payload(result)
    assert "review" in payload
    assert payload["review"]["policy"].startswith("native comments")


@pytest.mark.parametrize("fixture", ["comps", "lbo", "sotp", "statement-export", "scenario-sensitivity"])
def test_every_model_skill_builds_through_the_cli(tmp_path, fixture):
    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, fixture)
    result = _run(workspace, "build-xlsx", "--spec", spec, "--out", f"outputs/{fixture}.xlsx", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    artifact = workspace / "outputs" / f"{fixture}.xlsx"
    assert artifact.is_file()
    assert (workspace / "outputs" / f"{fixture}.xlsx.manifest.json").is_file()


def test_tampered_model_values_sidecar_is_rejected(tmp_path):
    from office import pptx_refresh
    from office.paths import StaleError

    workspace = tmp_path / "ws"
    spec = _copy_spec(workspace, "3-statement")
    assert _run(workspace, "build-xlsx", "--spec", spec, "--out", "outputs/model.xlsx").returncode == 0
    (workspace / "specs" / "deck.json").write_text(json.dumps(_deck_spec()), encoding="utf-8")
    assert _run(workspace, "build-pptx", "--spec", "specs/deck.json", "--out", "outputs/deck.pptx", "--model", "outputs/model.xlsx").returncode == 0
    sidecar = workspace / "outputs" / "model.xlsx.values.json"
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["values"]["Model!B3"] = 999
    sidecar.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(StaleError):
        pptx_refresh.plan_sync(workspace / "outputs" / "deck.pptx", workspace / "outputs" / "model.xlsx")
