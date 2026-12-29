"""Office artifact manifest: provenance, gates, staleness (spec 073 FR-100–FR-107)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import KERNEL_VERSION
from .paths import GateError, StaleError, UsageError, contracts_dir

MANIFEST_VERSION = "1.1"
SPEC_VERSION = "2.0"
MANIFEST_SUFFIX = ".manifest.json"
SOURCES_SUFFIX = ".sources.json"
SCHEMA_NAME = "office-manifest.schema.json"

REQUIRED_GATES = {
    "xlsx": (
        "as-of",
        "structure",
        "numeric-provenance",
        "formula-error",
        "hardcode",
        "checks-tie",
        "source",
        "template",
        "manifest",
        "office-compat",
    ),
    "pptx": (
        "structure",
        "deck-argument",
        "source",
        "template",
        "design-conformance",
        "visual-render",
        "number-consistency",
        "traceability",
        "manifest",
        "office-compat",
    ),
}

GATE_PROFILE_ARTIFACTS = {
    "workbook-edit": "xlsx",
    "analyst-supplied": "xlsx",
    "deck-refresh": "pptx",
}
GATE_PROFILE_GATES = {
    "workbook-edit": (
        "edit-checkpoint",
        "preservation",
        "formula-error",
        "structure",
        "office-compat",
        "manifest",
    ),
    "analyst-supplied": ("structure", "office-compat", "template", "formula-error", "manifest"),
}

BLOCKING_GATE_IDS = {
    "office-compat",
    "as-of",
    "numeric-provenance",
    "formula-error",
    "hardcode",
    "checks-tie",
    "chart",
    "source",
    "structure",
    "template",
    "deck-argument",
    "pitch-skeleton",
    "pitch-argument",
    "number-consistency",
    "visual-render",
    "design-conformance",
    "traceability",
    "language",
    "date",
    "narrative",
    "contrast",
    "typography",
    "date-format",
    "manifest",
    "preservation",
    "edit-checkpoint",
    "cost-regression",
}


# --------------------------------------------------------------------------
# Hashing


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    path = Path(path)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def sha256_json(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256_bytes(payload.encode("utf-8"))


def manifest_digest(manifest: Mapping[str, Any]) -> str:
    body = {key: value for key, value in manifest.items() if key != "manifest_hash"}
    return sha256_json(body)


# --------------------------------------------------------------------------
# Construction


def manifest_path(artifact_path: str | Path) -> Path:
    artifact = Path(artifact_path)
    return artifact.with_name(artifact.name + MANIFEST_SUFFIX)


def sources_path(artifact_path: str | Path) -> Path:
    artifact = Path(artifact_path)
    return artifact.with_name(artifact.name + SOURCES_SUFFIX)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def make_gate(gate_id: str, status: str = "not_run", findings: Sequence[str] | None = None) -> dict:
    if status not in {"pass", "warn", "fail", "not_run"}:
        raise UsageError(f"invalid gate status: {status}")
    return {"id": gate_id, "status": status, "findings": list(findings or [])}


def new_manifest(
    *,
    artifact_path: str | Path,
    artifact_type: str,
    spec_version: str,
    spec_hash: str,
    template: Mapping[str, Any],
    tokens: Mapping[str, Any],
    profile: Mapping[str, Any],
    source_hashes: Sequence[str],
    as_of_date: str,
    gates: Sequence[Mapping[str, Any]],
    warnings: Sequence[str] = (),
    model_kind: str | None = None,
    deck_type: str | None = None,
    model_hash: str | None = None,
    deck_hash: str | None = None,
    artifact_version: str = "v1",
    status: str = "built",
    recalc: Mapping[str, Any] | None = None,
    render: Mapping[str, Any] | None = None,
    qc: Mapping[str, Any] | None = None,
    as_of_cutoff: str | None = None,
    as_of_gate: Mapping[str, Any] | None = None,
    applied_change_set: Sequence[Mapping[str, Any]] | None = None,
    pitch_rubric: Mapping[str, Any] | None = None,
    gate_profile: str = "build",
) -> dict:
    """Assemble a schema-valid manifest. Hashes are formatted `sha256:<hex>`."""
    if artifact_type not in {"xlsx", "pptx"}:
        raise UsageError(f"unsupported artifact type: {artifact_type}")
    if not source_hashes:
        raise UsageError("a manifest requires at least one source hash")
    from .deps import version_report

    artifact = Path(artifact_path)
    manifest: dict[str, Any] = {
        "manifest_version": MANIFEST_VERSION,
        "gate_profile": gate_profile,
        "artifact": {
            "type": artifact_type,
            "path": artifact.name,
            "artifact_version": artifact_version,
            "status": status,
        },
        "producer": {"name": "agentii-office-kernel", "version": KERNEL_VERSION},
        "environment": version_report(),
        "spec": {"version": spec_version, "hash": spec_hash},
        "template": dict(template),
        "tokens": dict(tokens),
        "profile": dict(profile),
        "source_hashes": list(source_hashes),
        "as_of_date": as_of_date,
        "generated_at": utc_now(),
        "recalc": dict(
            recalc
            or {"status": "not_run", "total_formulas": 0, "total_errors": 0, "not_computed": []}
        ),
        "render": dict(render or {"status": "not_run"}),
        "qc": dict(qc or {"status": "not_run", "findings_summary": {}}),
        "gates": [dict(gate) for gate in gates] or [make_gate("manifest")],
        "warnings": list(warnings),
        "manifest_hash": "sha256:" + "0" * 64,
    }
    if model_kind:
        manifest["spec"]["model_kind"] = model_kind
    if deck_type:
        manifest["spec"]["deck_type"] = deck_type
    if model_hash:
        manifest["model_hash"] = model_hash
    if deck_hash:
        manifest["deck_hash"] = deck_hash
    if as_of_cutoff:
        manifest["as_of_cutoff"] = as_of_cutoff
    if as_of_gate:
        manifest["as_of_gate"] = dict(as_of_gate)
    if applied_change_set is not None:
        manifest["applied_change_set"] = [dict(change) for change in applied_change_set]
    if pitch_rubric is not None:
        manifest["pitch_rubric"] = dict(pitch_rubric)
    manifest["manifest_hash"] = manifest_digest(manifest)
    return manifest


def record_gate(manifest: dict, gate_id: str, status: str, findings: Sequence[str] | None = None) -> None:
    """Insert or replace a gate record, then reseal the manifest hash."""
    entry = make_gate(gate_id, status, findings)
    gates = [gate for gate in manifest.get("gates", []) if gate.get("id") != gate_id]
    gates.append(entry)
    manifest["gates"] = gates
    manifest["manifest_hash"] = "sha256:" + "0" * 64
    manifest["manifest_hash"] = manifest_digest(manifest)


def required_gates(artifact_type: str) -> tuple[str, ...]:
    return REQUIRED_GATES.get(artifact_type, ())


def required_gates_for(manifest: Mapping[str, Any]) -> tuple[str, ...]:
    """Required gates for this artifact; v2.1/v2.2 pitch decks add the pitch gates.

    Edit and analyst-adoption manifests are not fresh builds: they carry only the
    gates their operation can honestly evaluate. The profile id is part of the
    delivered manifest, so a reader can see which set applies.
    """
    artifact_type = (manifest.get("artifact") or {}).get("type", "")
    gate_profile = str(manifest.get("gate_profile") or "build")
    expected_type = GATE_PROFILE_ARTIFACTS.get(gate_profile)
    if expected_type and expected_type != artifact_type:
        # A mismatched profile must not select a weaker gate set.
        gates = list(required_gates(artifact_type))
    elif gate_profile in GATE_PROFILE_GATES:
        gates = list(GATE_PROFILE_GATES[gate_profile])
    else:
        gates = list(required_gates(artifact_type))
    spec = manifest.get("spec") or {}
    if (
        artifact_type == "pptx"
        and spec.get("deck_type") == "pitch-deck"
        and str(spec.get("version")) in {"2.1", "2.2"}
    ):
        gates.extend(["pitch-skeleton", "pitch-argument", "pitch-rubric"])
    return tuple(dict.fromkeys(gates))


def blocking_gates_missing(manifest: Mapping[str, Any]) -> list[str]:
    present = {gate.get("id") for gate in manifest.get("gates", []) if gate.get("status") != "not_run"}
    return [gate for gate in required_gates_for(manifest) if gate not in present]


def failing_blocking_gates(manifest: Mapping[str, Any]) -> list[str]:
    failures = []
    for gate in manifest.get("gates", []):
        if gate.get("status") == "fail" and gate.get("id") in BLOCKING_GATE_IDS:
            failures.append(gate.get("id"))
    return failures


# --------------------------------------------------------------------------
# Loading, validation, writing


def _load_schema() -> dict:
    schema_file = contracts_dir() / SCHEMA_NAME
    if not schema_file.is_file():
        raise GateError(f"manifest schema not found: {schema_file}")
    return json.loads(schema_file.read_text(encoding="utf-8"))


def validate_manifest(manifest: Mapping[str, Any]) -> None:
    import jsonschema

    try:
        jsonschema.Draft202012Validator(_load_schema()).validate(manifest)
    except jsonschema.ValidationError as exc:
        location = "/".join(str(part) for part in exc.absolute_path) or "<root>"
        raise GateError(f"manifest invalid at {location}: {exc.message}") from exc


def manifest_payload_issues(manifest: Mapping[str, Any]) -> list[str]:
    """Validate the manifest payload before it is written.

    The ``manifest`` gate previously passed unconditionally. This checks the
    schema, required gates (excluding the manifest gate being recorded now) and
    blocking failures, so a malformed payload fails closed.
    """
    issues: list[str] = []
    try:
        validate_manifest(manifest)
    except GateError as exc:
        issues.append(str(exc))
    artifact_type = (manifest.get("artifact") or {}).get("type", "")
    gate_profile = str(manifest.get("gate_profile") or "build")
    expected_type = GATE_PROFILE_ARTIFACTS.get(gate_profile)
    if expected_type and expected_type != artifact_type:
        issues.append(
            f"gate_profile {gate_profile} requires a {expected_type} artifact, not {artifact_type}"
        )
    present = {
        str(gate.get("id"))
        for gate in manifest.get("gates", [])
        if gate.get("status") != "not_run"
    }
    for gate in required_gates_for(manifest):
        if gate == "manifest":
            continue
        if gate not in present:
            issues.append(f"missing gate {gate}")
    for gate in manifest.get("gates", []):
        if gate.get("status") == "fail" and gate.get("id") in BLOCKING_GATE_IDS:
            issues.append(f"blocking gate {gate.get('id')} failed")
    return issues


def load_manifest(artifact_path: str | Path) -> dict:
    path = manifest_path(artifact_path)
    if not path.is_file():
        raise GateError(f"manifest not found: {path.name}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise GateError(f"manifest is not valid JSON: {path.name}") from exc
    validate_manifest(manifest)
    expected = manifest_digest(manifest)
    if manifest.get("manifest_hash") != expected:
        raise GateError(f"manifest hash mismatch: {path.name}")
    return manifest


def write_manifest(
    artifact_path: str | Path,
    manifest: dict,
    *,
    source_files: Mapping[str, str | Path] | None = None,
    validate_payload: bool = True,
) -> Path:
    """Validate, reseal and write the manifest (and its source-path sidecar).

    A deliverable manifest must pass the same payload check as the ``manifest``
    gate. Tests that need to write a deliberately invalid manifest for staleness
    verification can opt out with ``validate_payload=False``.
    """
    manifest["manifest_hash"] = "sha256:" + "0" * 64
    manifest["manifest_hash"] = manifest_digest(manifest)
    validate_manifest(manifest)
    if validate_payload:
        issues = manifest_payload_issues(manifest)
        if issues:
            raise GateError("manifest: " + "; ".join(issues))
    destination = manifest_path(artifact_path)
    destination.write_text(
        json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"
    )
    if source_files is not None:
        sidecar = sources_path(artifact_path)
        sidecar.write_text(
            json.dumps({key: str(value) for key, value in source_files.items()}, indent=2) + "\n",
            encoding="utf-8",
        )
    return destination


def read_sources(artifact_path: str | Path) -> dict[str, str]:
    sidecar = sources_path(artifact_path)
    if not sidecar.is_file():
        return {}
    try:
        return json.loads(sidecar.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


# --------------------------------------------------------------------------
# Verification


def _compare(label: str, recorded: str | None, current: str | None, stale: list[str], errors: list[str]) -> None:
    if recorded is None:
        return
    if current is None:
        errors.append(f"{label}: current file missing")
        return
    if recorded != current:
        stale.append(label)


def verify_manifest(
    artifact_path: str | Path,
    *,
    source_files: Mapping[str, str | Path] | None = None,
    model_path: str | Path | None = None,
    template_path: str | Path | None = None,
    tokens_path: str | Path | None = None,
    profile_path: str | Path | None = None,
    strict: bool = False,
) -> dict:
    """Check schema, seal, artifact hash and every recorded input for staleness."""
    artifact = Path(artifact_path)
    if not artifact.is_file():
        raise GateError(f"artifact not found: {artifact.name}")
    manifest = load_manifest(artifact)
    recorded_files = dict(read_sources(artifact))
    recorded_files.update({key: str(value) for key, value in (source_files or {}).items()})
    if model_path is not None:
        recorded_files["model"] = str(model_path)
    if template_path is not None:
        recorded_files["template"] = str(template_path)
    if tokens_path is not None:
        recorded_files["tokens"] = str(tokens_path)
    if profile_path is not None:
        recorded_files["profile"] = str(profile_path)

    stale: list[str] = []
    errors: list[str] = []

    # Artifact integrity (the artifact is the model for a workbook).
    actual = sha256_file(artifact)
    if manifest["artifact"]["type"] == "pptx":
        _compare("deck", manifest.get("deck_hash"), actual, stale, errors)
    else:
        _compare("model", manifest.get("model_hash"), actual, stale, errors)

    # Source register hashes: every declared source file must still hash to a
    # value the manifest recorded.
    expected_sources = list(manifest.get("source_hashes") or [])
    for key, value in sorted(recorded_files.items()):
        if key in {"model", "template", "tokens"}:
            continue
        if key != "spec" and not key.startswith("source"):
            continue
        path = Path(value)
        current = None if not path.is_file() else sha256_file(path)
        if key == "spec":
            recorded = (manifest.get("spec") or {}).get("hash")
            _compare("spec", recorded, current, stale, errors)
        elif current is None:
            errors.append(f"{key}: current file missing")
        elif current not in expected_sources:
            stale.append(key)

    # Named inputs.
    if "model" in recorded_files and manifest["artifact"]["type"] == "pptx":
        path = Path(recorded_files["model"])
        _compare("model", manifest.get("model_hash"), sha256_file(path) if path.is_file() else None, stale, errors)
    if "template" in recorded_files:
        path = Path(recorded_files["template"])
        recorded_template = (manifest.get("template") or {}).get("source_hash")
        _compare("template", recorded_template, sha256_file(path) if path.is_file() else None, stale, errors)
    if "tokens" in recorded_files:
        path = Path(recorded_files["tokens"])
        _compare("tokens", (manifest.get("tokens") or {}).get("hash"), sha256_file(path) if path.is_file() else None, stale, errors)
    if "profile" in recorded_files:
        path = Path(recorded_files["profile"])
        current = sha256_file(path) if path.is_file() else None
        if current is None:
            errors.append("profile: current file missing")
        elif current not in expected_sources:
            stale.append("profile")

    render = manifest.get("render") or {}
    if render.get("status") == "rendered":
        recorded_render = [render.get("pdf")] if render.get("pdf") else []
        recorded_render.extend(render.get("pngs") or [])
        for item in recorded_render:
            if item and not Path(item).is_file():
                errors.append(f"render evidence missing: {item}")

    missing_gates = blocking_gates_missing(manifest)
    failed = failing_blocking_gates(manifest)
    result = {
        "ok": not stale and not errors and not failed and not missing_gates,
        "stale": stale,
        "errors": errors,
        "missing_gates": missing_gates,
        "failed_gates": failed,
        "gates": {gate["id"]: gate["status"] for gate in manifest.get("gates", [])},
        "artifact_status": manifest["artifact"].get("status"),
    }
    if strict and stale:
        raise StaleError(f"stale artifact: {', '.join(sorted(set(stale)))}")
    return result


def mark_stale(artifact_path: str | Path, reasons: Iterable[str]) -> dict:
    manifest = load_manifest(artifact_path)
    manifest["artifact"]["status"] = "stale"
    for reason in reasons:
        if reason not in manifest["warnings"]:
            manifest["warnings"].append(f"stale: {reason}")
    write_manifest(artifact_path, manifest)
    return manifest


def gate_history(manifest: Mapping[str, Any]) -> list[dict]:
    return list(manifest.get("gates", []))
