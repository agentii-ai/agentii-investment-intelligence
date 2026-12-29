"""Template registry: register, list, resolve, refuse (spec 073 FR-020–FR-029)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import yaml

from .paths import UsageError, kit_root

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
KINDS = {"xlsx", "pptx"}
STATUSES = {"active", "deprecated", "planned", "refused"}
HOUSE_TEMPLATES = {"xlsx": "house-3statement", "pptx": "house-research-deck"}


@dataclass
class TemplateProfile:
    """Placeholder for the D2 ingestion profile (theme/fonts/styles provenance)."""

    template_id: str
    version: str
    kind: str
    theme_fonts: dict[str, str] = field(default_factory=dict)
    palette: list[str] = field(default_factory=list)
    layouts: list[str] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "template_id": self.template_id,
            "version": self.version,
            "kind": self.kind,
            "theme_fonts": self.theme_fonts,
            "palette": self.palette,
            "layouts": self.layouts,
            "notes": self.notes,
        }


@dataclass
class TemplateEntry:
    id: str
    version: str
    kind: str
    owner: str
    vertical: str
    tokens_version: str
    path: str
    gates: list[str]
    status: str = "active"
    description: str = ""
    profile: TemplateProfile | None = None

    def to_dict(self) -> dict:
        payload = {
            "id": self.id,
            "version": self.version,
            "kind": self.kind,
            "owner": self.owner,
            "vertical": self.vertical,
            "tokens_version": self.tokens_version,
            "path": self.path,
            "gates": list(self.gates),
            "status": self.status,
            "description": self.description,
        }
        if self.profile:
            payload["profile"] = self.profile.to_dict()
        return payload


def registry_path() -> Path:
    env = os.environ.get("AGENTII_TEMPLATE_REGISTRY")
    if env:
        return Path(env)
    return kit_root() / "templates" / "office" / "registry.yaml"


def _parse_entry(raw: dict) -> TemplateEntry:
    for key in ("id", "version", "kind", "owner", "vertical", "tokens_version", "path", "gates"):
        if key not in raw:
            raise UsageError(f"template entry missing {key}: {raw.get('id', '<unknown>')}")
    if raw["kind"] not in KINDS:
        raise UsageError(f"template {raw['id']} has invalid kind {raw['kind']}")
    if not SEMVER.match(str(raw["version"])):
        raise UsageError(f"template {raw['id']} version is not semver")
    if not SEMVER.match(str(raw["tokens_version"])):
        raise UsageError(f"template {raw['id']} tokens_version is not semver")
    status = raw.get("status", "active")
    if status not in STATUSES:
        raise UsageError(f"template {raw['id']} has invalid status {status}")
    gates = list(raw["gates"])
    if not gates:
        raise UsageError(f"template {raw['id']} declares no gates")
    return TemplateEntry(
        id=str(raw["id"]),
        version=str(raw["version"]),
        kind=str(raw["kind"]),
        owner=str(raw["owner"]),
        vertical=str(raw["vertical"]),
        tokens_version=str(raw["tokens_version"]),
        path=str(raw["path"]),
        gates=gates,
        status=status,
        description=str(raw.get("description", "")),
    )


class TemplateRegistry:
    def __init__(self, entries: Iterable[TemplateEntry] | None = None):
        self._entries: dict[tuple[str, str], TemplateEntry] = {}
        for entry in entries or []:
            self.register(entry)

    @classmethod
    def load(cls, path: str | Path | None = None) -> "TemplateRegistry":
        path = Path(path) if path else registry_path()
        if not path.is_file():
            raise UsageError(f"template registry not found: {path}")
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        entries = [_parse_entry(raw) for raw in payload.get("templates") or []]
        registry = cls(entries)
        registry.source = str(path)
        registry.declared_version = payload.get("registry_version", "1.0")
        return registry

    def register(self, entry: TemplateEntry) -> None:
        key = (entry.id, entry.version)
        if key in self._entries:
            raise UsageError(f"duplicate template {entry.id}@{entry.version}")
        self._entries[key] = entry

    def list(self, kind: str | None = None, vertical: str | None = None) -> list[TemplateEntry]:
        entries = sorted(self._entries.values(), key=lambda item: (item.id, item.version))
        if kind:
            entries = [entry for entry in entries if entry.kind == kind]
        if vertical:
            entries = [entry for entry in entries if entry.vertical == vertical]
        return entries

    def resolve(self, template_id: str, version: str | None = None) -> TemplateEntry:
        by_id = [
            entry
            for (tid, _), entry in self._entries.items()
            if tid == template_id
        ]
        if not by_id:
            suffix = f"@{version}" if version else ""
            raise UsageError(f"unregistered template: {template_id}{suffix}")
        if version:
            matched = [entry for entry in by_id if entry.version == version]
            if not matched:
                raise UsageError(f"unregistered template: {template_id}@{version}")
            entry = matched[0]
        else:
            usable = [entry for entry in by_id if entry.status in {"active", "deprecated"}]
            if not usable:
                entry = sorted(by_id, key=lambda item: item.version)[-1]
            else:
                usable.sort(key=lambda item: tuple(int(part) for part in item.version.split(".")))
                entry = usable[-1]
        if entry.status == "refused":
            raise UsageError(f"template {template_id} is refused and cannot be used")
        if entry.status == "planned":
            raise UsageError(f"template {template_id} is planned but not built")
        return entry

    def resolve_or_house(self, template_id: str, version: str | None = None, kind: str | None = None) -> tuple[TemplateEntry, bool]:
        """Return the requested template, or the house template with `substituted=True`."""
        try:
            return self.resolve(template_id, version), False
        except UsageError:
            house_id = HOUSE_TEMPLATES.get(kind or "")
            if not house_id:
                raise
            return self.resolve(house_id), True

    def refuse(self, template_id: str, version: str, reason: str) -> TemplateEntry:
        entry = self.resolve(template_id, version)
        entry.status = "refused"
        entry.description = reason
        return entry

    def to_yaml(self) -> str:
        payload = {
            "registry_version": "1.0",
            "templates": [entry.to_dict() for entry in self.list()],
        }
        return yaml.safe_dump(payload, sort_keys=False)
