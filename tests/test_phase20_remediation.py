"""Regression tests for the fourth analyze pass (Phase 20, 2026-12-07).

The findings: edit/adoption manifests were written without required gates or
payload validation; a refresh without a manifest hardcoded a pitch deck; the
risk gate ignored a table declared as a content block; pillar evidence was
never resolved to a source; and the records still carried pre-Phase-19 counts.
"""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from office import manifest as mf, pitch_argument, pptx_build, pptx_refresh, xlsx_build, xlsx_edit
from office.paths import GateError

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
SPEC = KIT.parent / "specs" / "073-financial-xlsx-pptx"
FIXTURES = KIT / "tests" / "fixtures" / "office"
WORKBOOKS = FIXTURES / "workbooks"
PLANS = FIXTURES / "slide-plans"
MODEL = WORKBOOKS / "deck-model.xlsx"


def _patch(tmp_path: Path, cell: str = "Inputs!B2", value: float = 125.0) -> Path:
    path = tmp_path / "patch.json"
    path.write_text(json.dumps({"edits": [{"cell": cell, "value": value}]}), encoding="utf-8")
    return path


def _write_artifact(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", "<workbook/>")
    return path


def _manifest(profile: str, artifact: Path, gate_profile: str = "build") -> dict:
    return mf.new_manifest(
        artifact_path=artifact,
        artifact_type="xlsx",
        spec_version="2.0",
        spec_hash="sha256:" + "0" * 64,
        template={"id": "house-3statement", "version": "1.0.0"},
        tokens={"version": "1.2.0", "hash": "sha256:" + "1" * 64},
        profile={"id": profile, "version": "1.0.0"},
        source_hashes=["sha256:" + "2" * 64],
        as_of_date="2026-06-30",
        gates=[mf.make_gate("manifest", "pass")],
        gate_profile=gate_profile,
    )


def _pitch_spec(*, risk_blocks=None, evidence=None, source_footer="SMPL 10-K FY2025; Agentii model"):
    evidence = evidence or ["SMPL 10-K FY2025; Agentii model"]
    risk_blocks = risk_blocks if risk_blocks is not None else [{"type": "table", "ref": "risk-table"}]
    slides = [
        {"slide_index": 1, "kind": "content", "archetype": "title_thesis",
         "title": "Buy SMPL", "message": "m", "evidence_refs": ["SMPL 10-K FY2025"]},
        {"slide_index": 2, "kind": "content", "archetype": "company_snapshot",
         "title": "Snapshot", "message": "m", "evidence_refs": ["SMPL 10-K FY2025"]},
    ]
    for index in range(3, 6):
        slides.append({
            "slide_index": index, "kind": "content", "archetype": "pillar",
            "title": "Pillar", "message": "m", "evidence_refs": list(evidence),
            "source_footer": source_footer,
        })
    slides.extend([
        {"slide_index": 6, "kind": "content", "archetype": "catalyst",
         "title": "Catalyst", "message": "m",
         "content_blocks": [{"type": "timeline", "observable_event": "launch", "horizon": "near"}]},
        {"slide_index": 7, "kind": "content", "archetype": "valuation",
         "title": "Valuation", "message": "m", "evidence_refs": ["SMPL 10-K FY2025"]},
        {"slide_index": 8, "kind": "content", "archetype": "risk_rebuttal",
         "title": "Risks", "message": "m", "content_blocks": risk_blocks,
         "source_footer": source_footer},
        {"slide_index": 9, "kind": "content", "archetype": "returns_ask",
         "title": "Ask", "message": "m",
         "ask": {"target_price": 100, "upside_pct": 20, "horizon": "12m", "action": "buy"}},
    ])
    return {
        "deck_type": "pitch-deck",
        "spec_version": "2.2",
        "slides": slides,
        "tables": [{"id": "risk-table", "columns": ["Risk", "Rebuttal"], "rows": [["a", "b"]]}],
    }


# ---------------------------------------------------------------------------
# Manifest honesty


def test_write_manifest_rejects_missing_required_gates(tmp_path):
    artifact = _write_artifact(tmp_path / "model.xlsx")
    manifest = _manifest("demo", artifact)
    manifest["gates"] = [mf.make_gate("as-of", "pass"), mf.make_gate("manifest", "pass")]
    with pytest.raises(GateError, match="missing gate"):
        mf.write_manifest(artifact, manifest)


def test_edit_without_a_manifest_writes_a_valid_manifest(tmp_path):
    built = Path(xlsx_build.build_workbook(
        spec_path=WORKBOOKS / "dcf.json", out_path=tmp_path / "dcf.xlsx"
    )["artifact"])
    source = tmp_path / "source.xlsx"
    shutil.copyfile(built, source)  # no manifest and no source sidecar
    out = tmp_path / "edited.xlsx"
    xlsx_edit.update_workbook(path=source, patch_path=_patch(tmp_path), out_path=out)
    manifest = mf.load_manifest(out)
    assert manifest["profile"]["id"] == "workbook-edit"
    assert mf.verify_manifest(out)["ok"] is True
    assert manifest["tokens"]["hash"] == mf.sha256_file(KIT / "templates" / "design-tokens.json")
    assert any("as-of" in warning for warning in manifest["warnings"])


def test_adopted_model_writes_a_valid_manifest(tmp_path):
    built = Path(xlsx_build.build_workbook(
        spec_path=WORKBOOKS / "dcf.json", out_path=tmp_path / "dcf.xlsx"
    )["artifact"])
    out = tmp_path / "adopted.xlsx"
    xlsx_build.adopt_existing_model(model_path=built, out_path=out, as_of_date="2026-06-30")
    manifest = mf.load_manifest(out)
    assert manifest["profile"]["id"] == "analyst-supplied"
    assert mf.verify_manifest(out)["ok"] is True


def test_refresh_without_a_manifest_does_not_claim_a_pitch_deck(tmp_path):
    deck = pptx_build.build_deck(
        spec_path=PLANS / "industry-peer.json", out_path=tmp_path / "sector.pptx", model_path=MODEL
    )
    source = tmp_path / "no-manifest.pptx"
    shutil.copyfile(deck["artifact"], source)
    sidecar = Path(deck["artifact"]).with_name(Path(deck["artifact"]).name + ".sources.json")
    shutil.copyfile(sidecar, source.with_name(source.name + ".sources.json"))
    qc = {
        "ok": True,
        "issues": [],
        "numbers": [],
        "design": [],
        "gates": {
            gate: "pass"
            for gate in (
                "structure", "deck-argument", "source", "design-conformance",
                "visual-render", "number-consistency", "traceability", "language",
                "date", "narrative", "contrast", "typography", "date-format",
            )
        },
    }
    render_pdf = tmp_path / "render.pdf"
    render_pdf.write_bytes(b"%PDF-1.4")
    manifest = pptx_refresh._manifest_from_check(
        source, source, qc,
        {"ok": True, "status": "rendered", "pngs": [], "pdf": str(render_pdf)},
    )
    assert manifest["spec"]["deck_type"] == "sector-overview"
    assert manifest["spec"]["version"] == "2.0"
    assert manifest["profile"]["id"] == "deck-refresh"
    assert mf.verify_manifest(source)["ok"] is True


def test_required_gate_sets_follow_the_manifest_profile(tmp_path):
    artifact = _write_artifact(tmp_path / "model.xlsx")
    edit = mf.required_gates_for(_manifest("workbook-edit", artifact, "workbook-edit"))
    analyst = mf.required_gates_for(_manifest("analyst-supplied", artifact, "analyst-supplied"))
    assert "edit-checkpoint" in edit and "as-of" not in edit
    assert "template" in analyst and "as-of" not in analyst


# ---------------------------------------------------------------------------
# Pitch argument integrity


def test_risk_rebuttal_accepts_a_table_declared_as_a_content_block():
    issues = pitch_argument.pitch_argument_issues(_pitch_spec())
    assert not [issue for issue in issues if "risk slide" in issue], issues


def test_risk_rebuttal_without_a_table_still_fails():
    issues = pitch_argument.pitch_argument_issues(_pitch_spec(risk_blocks=[]))
    assert any("risk slide" in issue for issue in issues), issues


def test_pillar_evidence_must_resolve_to_the_slide_source():
    assert not pitch_argument.pillar_evidence_issues(_pitch_spec())
    issues = pitch_argument.pillar_evidence_issues(_pitch_spec(evidence=["made-up claim"]))
    assert any("does not resolve" in issue for issue in issues), issues


# ---------------------------------------------------------------------------
# Record reconciliation


def test_spec_status_records_gate_v():
    status = next(
        line for line in (SPEC / "spec.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("**Status**")
    )
    assert "Gate V" in status and "1518 passed" in status


def test_spec_dependencies_name_the_current_contracts():
    line = next(
        line for line in (SPEC / "spec.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("- **Contracts**")
    )
    assert "workbook-spec.schema.json" in line
    assert "deck-spec.schema.json" in line
    assert "office-manifest.schema.json" in line
    assert "xlsx_spec.schema.json" not in line
    assert "pptx_spec.schema.json" not in line


def test_plan_total_includes_phase_19():
    line = next(
        line for line in (SPEC / "plan.md").read_text(encoding="utf-8").splitlines()
        if "bringing the total to" in line
    )
    assert "295" in line, line


def test_t212_reports_the_full_reference_sweep():
    line = next(
        line for line in (SPEC / "tasks.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("- [X] T212")
    )
    assert "131/131" in line and "23/131" not in line, line


def test_rubric_dimension_names_match_the_schema():
    text = (SPEC / "spec.md").read_text(encoding="utf-8")
    for prefix in ("- **FR-082**", "- **FR-085**", "- **FR-142**", "- **SC-023"):
        row = next(line for line in text.splitlines() if line.startswith(prefix))
        for name in ("thesis_clarity", "evidence_quality", "catalyst_specificity",
                     "valuation_rigor", "risk_handling"):
            assert name in row, (prefix, name)
        assert "thesis falsifiability" not in row, row


def test_sc010_scopes_the_pitch_title_limit():
    row = next(
        line for line in (SPEC / "spec.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("- **SC-010")
    )
    assert "12 words" in row and "pitch" in row.lower(), row


def test_legacy_pitch_warning_names_the_current_version():
    text = (KIT / "scripts" / "office" / "pptx_build.py").read_text(encoding="utf-8")
    assert "regenerate as 2.2" in text
    assert "regenerate as 2.1" not in text
