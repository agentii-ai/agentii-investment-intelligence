#!/usr/bin/env python3
"""report_types.py — the report-type registry loader (spec 072 T009/T011).

One YAML per type under `plugins/vertical-plugins/scenarios/report-types/`, plus
an `index.yaml` carrying `registry_version`. Every file validates against
`contracts/report-type.schema.json`; the loader enforces semver, unique ids, a
non-empty type list and a resolvable `authoring_checklist` path.

The registry is the single source of truth for the four v1 types. A type that
cannot name an executable data-surface check is a schema error, not a conceptual
promise: `check_surfaces` evaluates each check and fails closed naming the
surface (FR-005).

Registry resolution order (all paths reported on failure):
  1. $AGENTII_KIT_ROOT/plugins/vertical-plugins/scenarios/report-types
  2. $CLAUDE_PLUGIN_ROOT/report-types
  3. <kit>/plugins/vertical-plugins/scenarios/report-types
  4. <kit>/packaging/targets/generic-cli/report-types
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "contracts" / "report-type.schema.json"
REL = Path("plugins") / "vertical-plugins" / "scenarios" / "report-types"

_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


class RegistryError(ValueError):
    """The registry is missing, malformed, or names an unknown type."""


class SurfaceError(ValueError):
    """One or more required data surfaces are absent or empty."""

    def __init__(self, problems: list[str]):
        super().__init__("required data surfaces failed:\n- " + "\n- ".join(problems))
        self.problems = problems


def registry_candidates() -> list[Path]:
    out: list[Path] = []
    kit = os.environ.get("AGENTII_KIT_ROOT")
    if kit:
        out.append(Path(kit) / REL)
    plugin = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if plugin:
        out.append(Path(plugin) / "report-types")
    out.append(ROOT / REL)
    out.append(ROOT / "packaging" / "targets" / "generic-cli" / "report-types")
    return out


def registry_dir(explicit: str | Path | None = None) -> Path:
    if explicit:
        p = Path(explicit)
        if not p.is_dir():
            raise RegistryError(f"report-type registry not found: {p}")
        return p
    tried = registry_candidates()
    for p in tried:
        if p.is_dir():
            return p
    raise RegistryError(
        "report-type registry not found. Looked in:\n- "
        + "\n- ".join(str(p) for p in tried))


def _validate_type(doc: dict, path: Path) -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(doc),
                    key=lambda e: list(e.path))
    if errors:
        msgs = [f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}"
                for e in errors]
        raise RegistryError(f"{path}: schema validation failed:\n- "
                            + "\n- ".join(msgs))
    if not _SEMVER.match(str(doc.get("version", ""))):
        raise RegistryError(f"{path}: version must be semver")
    checklist = doc.get("authoring_checklist")
    if not checklist:
        raise RegistryError(f"{path}: authoring_checklist is required")
    # The checklist is resolved relative to the registry's skill root, then the
    # kit root. A missing file is a hard error: a type whose playbook is absent
    # is not a type.
    candidates = [
        path.parent.parent / "skills" / "agentii" / "report" / checklist,
        ROOT / "plugins" / "vertical-plugins" / "scenarios" / "skills"
        / "agentii" / "report" / checklist,
        ROOT / checklist,
    ]
    if not any(c.is_file() for c in candidates):
        raise RegistryError(
            f"{path}: authoring_checklist not found: {checklist} — tried "
            + ", ".join(str(c) for c in candidates))


def load_registry(explicit: str | Path | None = None) -> dict:
    """Load and validate the registry. Returns {registry_version, types, dir}."""
    d = registry_dir(explicit)
    index = d / "index.yaml"
    if not index.is_file():
        raise RegistryError(f"registry index not found: {index}")
    try:
        idx = yaml.safe_load(index.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise RegistryError(f"{index}: invalid YAML: {exc}") from exc
    version = str(idx.get("registry_version") or "")
    if not _SEMVER.match(version):
        raise RegistryError(f"{index}: registry_version must be semver")
    ids = idx.get("types")
    if not isinstance(ids, list) or not ids:
        raise RegistryError(f"{index}: types must be a non-empty list")
    types: dict[str, dict] = {}
    for tid in ids:
        path = d / f"{tid}.yaml"
        if not path.is_file():
            raise RegistryError(f"{index}: type '{tid}' has no file {path}")
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise RegistryError(f"{path}: invalid YAML: {exc}") from exc
        _validate_type(doc, path)
        if doc["id"] != tid:
            raise RegistryError(f"{path}: id {doc['id']!r} != index entry {tid!r}")
        if tid in types:
            raise RegistryError(f"{path}: duplicate type id {tid!r}")
        types[tid] = doc
    return {"registry_version": version, "types": types, "dir": d}


def get_type(registry: dict, type_id: str) -> dict:
    t = registry["types"].get(type_id)
    if t is None:
        valid = ", ".join(sorted(registry["types"]))
        raise RegistryError(
            f"unknown report type {type_id!r}; registry {registry['registry_version']} "
            f"offers: {valid}")
    return t


# ── data-surface checks (T011) ───────────────────────────────────────────────

def _metrics(thesis: Path) -> dict:
    f = thesis / "report" / "metrics.json"
    if not f.is_file():
        return {}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def _json_pointer(doc, pointer: str):
    if not pointer.startswith("/"):
        return None
    cur = doc
    for part in pointer.lstrip("/").split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(cur, dict):
            if part not in cur:
                return None
            cur = cur[part]
        else:
            return None
    return cur


def _check_one(thesis: Path, check: dict) -> tuple[bool, str]:
    kind = check.get("kind")
    if kind == "file_glob":
        pattern = check.get("pattern", "")
        hits = [p for p in thesis.glob(pattern) if p.is_file()]
        return (bool(hits), f"no file matches {pattern!r}")
    if kind == "metrics_series":
        need = int(check.get("min", 1))
        metrics = _metrics(thesis)
        tickers = metrics.get("tickers") or {}
        with_series = sum(1 for t in tickers.values()
                          if isinstance(t, dict) and t.get("key_metrics"))
        return (with_series >= need,
                f"metrics.json carries {with_series} ticker series, need >= {need}")
    if kind == "json_pointer":
        ptr = check.get("pointer", "")
        val = _json_pointer(_metrics(thesis), ptr)
        return (val is not None, f"metrics.json has no value at {ptr!r}")
    if kind == "pack_citation":
        pattern = check.get("pattern", r"agentii\.ai/v/[A-Z0-9]+/")
        pack = thesis / "report-input.md"
        if not pack.is_file():
            return (False, "report-input.md is missing")
        return (bool(re.search(pattern, pack.read_text(encoding="utf-8"))),
                f"report-input.md has no citation matching {pattern!r}")
    if kind == "prior_period":
        f = thesis / "report" / "prior-period.json"
        if not f.is_file():
            return (False, "report/prior-period.json is missing")
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            return (False, "report/prior-period.json is not valid JSON")
        return (bool(doc), "report/prior-period.json is empty")
    return (False, f"unknown check kind {kind!r}")


def check_surfaces(thesis: Path, type_def: dict) -> None:
    """Evaluate every declared surface; raise SurfaceError naming each failure."""
    problems: list[str] = []
    for surface in type_def.get("required_data_surfaces") or []:
        ok, reason = _check_one(thesis, surface.get("check") or {})
        if not ok:
            problems.append(
                f"{surface.get('id')}: {surface.get('description')} — {reason}")
    if problems:
        raise SurfaceError(problems)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Validate the report-type registry")
    ap.add_argument("--registry", default=None)
    ap.add_argument("--thesis", default=None, help="also evaluate a thesis's surfaces")
    ap.add_argument("--type", default=None)
    args = ap.parse_args()
    try:
        reg = load_registry(args.registry)
        print(f"registry OK {reg['registry_version']}: "
              + ", ".join(sorted(reg["types"])))
        if args.thesis:
            tid = args.type or "thematic"
            check_surfaces(Path(args.thesis), get_type(reg, tid))
            print(f"surfaces OK for {tid}")
        sys.exit(0)
    except (RegistryError, SurfaceError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
