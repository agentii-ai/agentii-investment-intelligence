"""Vertical Office profiles and readiness rules (spec 073 FR-160–FR-171)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import jsonschema
import yaml

from .paths import UsageError, contracts_dir, kit_root

PROFILE_SCHEMA = "vertical-profile.schema.json"
TIERS = {"V0", "V1", "V2", "V3", "meta"}
EXPECTED_VERTICALS = 14


def profiles_dir() -> Path:
    env = os.environ.get("AGENTII_OFFICE_PROFILES")
    if env:
        return Path(env)
    return kit_root() / "plugins" / "vertical-plugins" / "office-profiles"


def index_path() -> Path:
    return profiles_dir() / "index.yaml"


def _load_schema() -> dict:
    schema_path = contracts_dir() / PROFILE_SCHEMA
    if not schema_path.is_file():
        raise UsageError(f"vertical-profile schema not found: {schema_path}")
    return json.loads(schema_path.read_text(encoding="utf-8"))


def load_profile(path: str | Path) -> dict:
    path = Path(path)
    try:
        profile = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise UsageError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(profile, dict):
        raise UsageError(f"{path.name}: profile must be a mapping")
    try:
        jsonschema.Draft202012Validator(_load_schema()).validate(profile)
    except jsonschema.ValidationError as exc:
        location = "/".join(str(part) for part in exc.absolute_path) or "<root>"
        raise UsageError(f"{path.name}: schema violation at {location}: {exc.message}") from exc
    return profile


def profile_files() -> list[Path]:
    directory = profiles_dir()
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.glob("*.yaml") if path.name != "index.yaml")


def load_all() -> list[tuple[Path, dict]]:
    return [(path, load_profile(path)) for path in profile_files()]


def load_index() -> dict:
    path = index_path()
    if not path.is_file():
        raise UsageError(f"office profile index not found: {path}")
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if "profiles" not in payload:
        raise UsageError("office profile index has no profiles list")
    return payload


def _tier_findings(profile: dict) -> list[str]:
    findings: list[str] = []
    pid = profile.get("id", "<unknown>")
    tier = profile.get("tier")
    output = profile.get("output_profile") or {}
    formats = output.get("formats") or []
    if profile.get("orchestration_only") and tier != "meta":
        findings.append(f"{pid}: orchestration_only is only valid for tier meta")
    if tier in {"V0", "V1"}:
        if not formats:
            findings.append(f"{pid}: {tier} must declare at least one Office format")
        if not output.get("templates"):
            findings.append(f"{pid}: {tier} must declare at least one template")
        if not output.get("model_kinds") and "xlsx" in formats:
            findings.append(f"{pid}: declares xlsx but no model kind")
        if not output.get("deck_kinds") and "pptx" in formats:
            findings.append(f"{pid}: declares pptx but no deck kind")
    if tier in {"V2", "V3"}:
        checklist = profile.get("migration_checklist") or []
        if not checklist:
            findings.append(f"{pid}: {tier} must carry a migration checklist")
        for item in checklist:
            if item.get("status") == "done" and not item.get("evidence"):
                findings.append(f"{pid}: migration item '{item.get('item')}' is done without evidence")
    if tier == "meta":
        if not profile.get("orchestration_only"):
            findings.append(f"{pid}: meta/orchestration profile must declare orchestration_only true")
        if profile.get("office_need") != "none":
            findings.append(f"{pid}: meta/orchestration profile must have office_need none")
        if profile.get("office_enabled"):
            findings.append(f"{pid}: meta/orchestration profile cannot be office-enabled directly")
    return findings


def _scenario_findings(profile: dict) -> list[str]:
    findings: list[str] = []
    pid = profile.get("id", "<unknown>")
    scenarios = profile.get("use_scenarios") or []
    if not scenarios:
        findings.append(f"{pid}: declares no use scenario")
    output = profile.get("output_profile") or {}
    if output.get("formats") and not output.get("companion_summary"):
        findings.append(f"{pid}: Office output has no companion summary")
    if output.get("formats") and not output.get("degraded_fallback"):
        findings.append(f"{pid}: Office output has no degraded fallback")
    return findings


def enabled_findings(profile: dict) -> list[str]:
    """`office_enabled=true` requires a completed migration/pilot evidence trail."""
    findings: list[str] = []
    if not profile.get("office_enabled"):
        return findings
    pid = profile.get("id", "<unknown>")
    checklist = profile.get("migration_checklist") or []
    incomplete = [item for item in checklist if item.get("status") == "pending"]
    if incomplete:
        findings.append(f"{pid}: office-enabled with {len(incomplete)} pending migration items")
    return findings


def validate_all() -> dict:
    profiles = load_all()
    errors: list[str] = []
    ids: set[str] = set()
    tiers: dict[str, int] = {}
    for path, profile in profiles:
        pid = profile.get("id")
        if pid in ids:
            errors.append(f"duplicate profile id: {pid}")
        ids.add(pid)
        tiers[profile.get("tier")] = tiers.get(profile.get("tier"), 0) + 1
        errors.extend(_tier_findings(profile))
        errors.extend(_scenario_findings(profile))
        errors.extend(enabled_findings(profile))
    if len(profiles) != EXPECTED_VERTICALS:
        errors.append(f"expected {EXPECTED_VERTICALS} profiles, found {len(profiles)}")
    index_errors = _validate_index(profiles)
    errors.extend(index_errors)
    return {
        "ok": not errors,
        "profiles": len(profiles),
        "ids": sorted(ids),
        "tiers": tiers,
        "errors": errors,
    }


def _validate_index(profiles: list[tuple[Path, dict]]) -> list[str]:
    errors: list[str] = []
    try:
        index = load_index()
    except UsageError as exc:
        return [str(exc)]
    listed = {entry.get("id"): entry for entry in index.get("profiles") or []}
    actual = {profile.get("id"): profile for _, profile in profiles}
    missing = sorted(set(actual) - set(listed))
    extra = sorted(set(listed) - set(actual))
    for pid in missing:
        errors.append(f"index missing profile: {pid}")
    for pid in extra:
        errors.append(f"index lists unknown profile: {pid}")
    for pid in sorted(set(actual) & set(listed)):
        if listed[pid].get("tier") != actual[pid].get("tier"):
            errors.append(f"{pid}: index tier {listed[pid].get('tier')} != profile tier {actual[pid].get('tier')}")
    for pid, entry in listed.items():
        if entry.get("office_enabled") is True:
            profile = actual.get(pid) or {}
            pending = [item for item in profile.get("migration_checklist") or [] if item.get("status") == "pending"]
            if pending:
                errors.append(f"{pid}: office_enabled with {len(pending)} pending migration item(s)")
    return errors


def status(vertical: str) -> dict:
    for path, profile in load_all():
        if profile.get("id") == vertical or path.stem == vertical:
            return {
                "id": profile.get("id"),
                "tier": profile.get("tier"),
                "office_enabled": profile.get("office_enabled"),
                "formats": (profile.get("output_profile") or {}).get("formats", []),
                "use_scenarios": len(profile.get("use_scenarios") or []),
                "migration": profile.get("migration_checklist") or [],
                "findings": _tier_findings(profile) + _scenario_findings(profile),
            }
    raise UsageError(f"unknown vertical profile: {vertical}")


def list_profiles(tier: str | None = None) -> list[dict]:
    if tier and tier not in TIERS:
        raise UsageError(f"invalid tier: {tier}")
    rows = []
    for _, profile in load_all():
        if tier and profile.get("tier") != tier:
            continue
        output = profile.get("output_profile") or {}
        rows.append(
            {
                "id": profile.get("id"),
                "display_name": profile.get("display_name"),
                "tier": profile.get("tier"),
                "formats": output.get("formats", []),
                "office_enabled": profile.get("office_enabled"),
            }
        )
    return rows
