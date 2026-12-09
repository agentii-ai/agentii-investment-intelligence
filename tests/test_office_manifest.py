"""Manifest schema, hashes, staleness and quarantine (FR-100–FR-107)."""
from __future__ import annotations

import copy
import json
import zipfile
from pathlib import Path

import pytest

from office import manifest as mf
from office.paths import GateError, StaleError

pytestmark = pytest.mark.office


def _write_xlsx(path: Path, marker: str = "v1") -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", '<Types><Override PartName="/xl/workbook.xml"/></Types>')
        archive.writestr("xl/workbook.xml", f"<workbook>{marker}</workbook>")
    return path


def _inputs(tmp_path: Path) -> dict[str, Path]:
    spec = tmp_path / "spec.json"
    spec.write_text('{"spec_version": "2.0"}', encoding="utf-8")
    template = tmp_path / "template.xlsx"
    template.write_bytes(b"template-v1")
    tokens = tmp_path / "tokens.json"
    tokens.write_text('{"version": "1.2.0"}', encoding="utf-8")
    profile = tmp_path / "profile.yaml"
    profile.write_text("id: demo\n", encoding="utf-8")
    return {"spec": spec, "template": template, "tokens": tokens, "profile": profile}


def _manifest(tmp_path: Path, artifact: Path, inputs: dict[str, Path]) -> dict:
    return mf.new_manifest(
        artifact_path=artifact,
        artifact_type="xlsx",
        spec_version="2.0",
        spec_hash=mf.sha256_file(inputs["spec"]),
        model_kind="3-statement",
        template={
            "id": "house-3statement",
            "version": "1.0.0",
            "source_hash": mf.sha256_file(inputs["template"]),
        },
        tokens={"version": "1.2.0", "hash": mf.sha256_file(inputs["tokens"])},
        profile={"id": "demo", "version": "1.0.0"},
        source_hashes=[mf.sha256_file(inputs["spec"]), mf.sha256_file(inputs["profile"])],
        as_of_date="2026-06-30",
        model_hash=mf.sha256_file(artifact),
        gates=[
            mf.make_gate("as-of", "pass"),
            mf.make_gate("structure", "pass"),
            mf.make_gate("numeric-provenance", "pass"),
            mf.make_gate("formula-error", "pass"),
            mf.make_gate("hardcode", "pass"),
            mf.make_gate("checks-tie", "pass"),
            mf.make_gate("source", "pass"),
            mf.make_gate("template", "pass"),
            mf.make_gate("manifest", "pass"),
            mf.make_gate("office-compat", "pass"),
        ],
        recalc={"status": "success", "total_formulas": 3, "total_errors": 0, "not_computed": []},
        qc={"status": "passed", "findings_summary": {"critical": 0, "important": 0, "minor": 0}},
    )


def test_manifest_records_environment_versions(tmp_path):
    artifact = _write_xlsx(tmp_path / "model.xlsx")
    manifest = _manifest(tmp_path, artifact, _inputs(tmp_path))
    mf.validate_manifest(manifest)
    environment = manifest["environment"]
    assert environment["python"]
    assert environment["versions"]["openpyxl"]
    assert environment["versions"]["python-pptx"]
    assert isinstance(environment["renderer"], str)


def test_new_manifest_is_version_1_1_and_requires_environment(tmp_path):
    artifact = _write_xlsx(tmp_path / "model.xlsx")
    manifest = _manifest(tmp_path, artifact, _inputs(tmp_path))
    assert manifest["manifest_version"] == "1.1"
    assert manifest["environment"]["versions"]["openpyxl"]
    broken = copy.deepcopy(manifest)
    del broken["environment"]
    broken["manifest_hash"] = mf.manifest_digest(broken)
    with pytest.raises(GateError):
        mf.validate_manifest(broken)


def test_legacy_1_0_manifest_without_environment_still_validates(tmp_path):
    artifact = _write_xlsx(tmp_path / "model.xlsx")
    manifest = _manifest(tmp_path, artifact, _inputs(tmp_path))
    manifest["manifest_version"] = "1.0"
    del manifest["environment"]
    manifest["manifest_hash"] = mf.manifest_digest(manifest)
    mf.validate_manifest(manifest)


def test_manifest_roundtrip_and_hash(tmp_path):
    artifact = _write_xlsx(tmp_path / "model.xlsx")
    inputs = _inputs(tmp_path)
    manifest = _manifest(tmp_path, artifact, inputs)
    path = mf.write_manifest(
        artifact,
        manifest,
        source_files={"spec": inputs["spec"], "template": inputs["template"], "tokens": inputs["tokens"], "profile": inputs["profile"]},
    )
    assert path.is_file()
    loaded = mf.load_manifest(artifact)
    assert loaded["manifest_hash"] == mf.manifest_digest(loaded)
    assert mf.verify_manifest(artifact)["ok"] is True


def test_tampered_manifest_hash_fails(tmp_path):
    artifact = _write_xlsx(tmp_path / "model.xlsx")
    inputs = _inputs(tmp_path)
    manifest = _manifest(tmp_path, artifact, inputs)
    mf.write_manifest(artifact, manifest)
    stored = json.loads(mf.manifest_path(artifact).read_text(encoding="utf-8"))
    stored["as_of_date"] = "2020-01-01"
    mf.manifest_path(artifact).write_text(json.dumps(stored), encoding="utf-8")
    with pytest.raises(GateError, match="hash mismatch"):
        mf.load_manifest(artifact)


def test_missing_gate_blocks(tmp_path):
    artifact = _write_xlsx(tmp_path / "model.xlsx")
    inputs = _inputs(tmp_path)
    manifest = _manifest(tmp_path, artifact, inputs)
    manifest["gates"] = [mf.make_gate("as-of", "pass")]
    mf.write_manifest(artifact, manifest, validate_payload=False)
    result = mf.verify_manifest(artifact)
    assert "numeric-provenance" in result["missing_gates"]
    assert result["ok"] is False


def test_stale_model_detected(tmp_path):
    artifact = _write_xlsx(tmp_path / "model.xlsx")
    inputs = _inputs(tmp_path)
    manifest = _manifest(tmp_path, artifact, inputs)
    mf.write_manifest(artifact, manifest, source_files={"spec": inputs["spec"]})
    # Change the artifact after the manifest was sealed.
    _write_xlsx(artifact, marker="v2")
    result = mf.verify_manifest(artifact)
    assert "model" in result["stale"]
    with pytest.raises(StaleError):
        mf.verify_manifest(artifact, strict=True)


def test_stale_template_and_tokens(tmp_path):
    artifact = _write_xlsx(tmp_path / "model.xlsx")
    inputs = _inputs(tmp_path)
    manifest = _manifest(tmp_path, artifact, inputs)
    mf.write_manifest(
        artifact,
        manifest,
        source_files={"spec": inputs["spec"], "template": inputs["template"], "tokens": inputs["tokens"]},
    )
    inputs["template"].write_bytes(b"template-v2")
    inputs["tokens"].write_text('{"version": "1.3.0"}', encoding="utf-8")
    result = mf.verify_manifest(artifact)
    assert "template" in result["stale"]
    assert "tokens" in result["stale"]


def test_partial_build_quarantine(tmp_path, monkeypatch):
    from office.paths import quarantine_dir

    monkeypatch.setenv("AGENTII_WORKSPACE_ROOT", str(tmp_path))
    target = quarantine_dir() / "run-1"
    target.mkdir(parents=True)
    (target / "partial.xlsx").write_bytes(b"partial")
    assert target.is_dir()
    assert not (tmp_path / "delivered.xlsx").exists()


def test_manifest_requires_source_hash():
    with pytest.raises(Exception):
        mf.new_manifest(
            artifact_path="x.xlsx",
            artifact_type="xlsx",
            spec_version="2.0",
            spec_hash="sha256:" + "a" * 64,
            template={"id": "t", "version": "1.0.0"},
            tokens={"version": "1.2.0", "hash": "sha256:" + "b" * 64},
            profile={"id": "p", "version": "1.0.0"},
            source_hashes=[],
            as_of_date="2026-06-30",
            gates=[],
        )


def test_profile_change_is_stale(tmp_path, sample_workbook_spec):
    import json as _json

    from office import xlsx_build

    spec_path = tmp_path / "spec.json"
    spec_path.write_text(_json.dumps(sample_workbook_spec), encoding="utf-8")
    out = tmp_path / "model.xlsx"
    xlsx_build.build_workbook(spec_path=spec_path, out_path=out)
    profile = tmp_path / "models-and-pitches.yaml"
    profile.write_text("id: models-and-pitches\nprofile_version: 1.0.0\n", encoding="utf-8")
    assert mf.verify_manifest(out, profile_path=profile)["stale"] == ["profile"]


def test_missing_render_evidence_fails_verification(tmp_path):
    from pptx import Presentation
    from office import pptx_build, pptx_check

    deck = pptx_build.build_deck(
        spec_path=Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans" / "pitch-12.json",
        out_path=tmp_path / "deck.pptx",
        model_path=Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "deck-model.xlsx",
    )
    manifest = mf.load_manifest(Path(deck["artifact"]))
    png = Path(manifest["render"]["pngs"][0])
    png.unlink()
    result = mf.verify_manifest(Path(deck["artifact"]))
    assert result["ok"] is False
    assert any("render" in error for error in result["errors"])


def test_language_and_date_gates_are_blocking_in_manifests():
    manifest = {
        "artifact": {"type": "pptx"},
        "gates": [
            {"id": "language", "status": "fail"},
            {"id": "date", "status": "fail"},
            {"id": "narrative", "status": "pass"},
        ],
    }
    assert set(mf.failing_blocking_gates(manifest)) == {"language", "date"}
