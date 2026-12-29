"""Workspace path resolution and typed Office errors (spec 073 FR-120)."""
from __future__ import annotations

import os
from pathlib import Path


class OfficeError(Exception):
    """Base class for Office kernel errors with a CLI exit code."""

    exit_code = 1


class UsageError(OfficeError):
    exit_code = 1


class DependencyError(OfficeError):
    exit_code = 2


class RecalcError(OfficeError):
    exit_code = 3


class GateError(OfficeError):
    exit_code = 4


class PartialError(OfficeError):
    exit_code = 5


class QuarantineError(OfficeError):
    exit_code = 6


class StaleError(OfficeError):
    exit_code = 7


def kit_root() -> Path:
    """Return the `agentii-investment-intelligence` root."""
    return Path(__file__).resolve().parents[2]


def repo_root() -> Path:
    return kit_root().parent


def contracts_dir() -> Path:
    """Resolve the normative 073 contracts.

    Priority: AGENTII_073_CONTRACTS, the spec directory, then the kit mirror.
    """
    env = os.environ.get("AGENTII_073_CONTRACTS")
    candidates = []
    if env:
        candidates.append(Path(env))
    candidates.append(repo_root() / "specs" / "073-financial-xlsx-pptx" / "contracts")
    candidates.append(kit_root() / "contracts")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    raise UsageError("073 contracts directory not found")


def workspace_root() -> Path:
    """Return the configured workspace root, or the current directory."""
    root = os.environ.get("AGENTII_WORKSPACE_ROOT")
    return Path(root).expanduser().resolve() if root else Path.cwd().resolve()


def resolve_workspace_path(value: str | Path, *, must_exist: bool = False) -> Path:
    """Resolve a workspace-relative path and reject escapes."""
    raw = Path(value)
    if raw.is_absolute():
        raise UsageError(f"absolute paths are rejected: {value}")
    if any(part == ".." for part in raw.parts):
        raise UsageError(f"path traversal is rejected: {value}")
    root = workspace_root()
    resolved = (root / raw).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise UsageError(f"path escapes the workspace: {value}") from exc
    if must_exist and not resolved.exists():
        raise UsageError(f"path does not exist: {value}")
    return resolved


def ensure_within(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise UsageError(f"path escapes {root}: {path}") from exc
    return resolved


def quarantine_dir() -> Path:
    root = workspace_root() / ".office" / "tmp"
    root.mkdir(parents=True, exist_ok=True)
    return root
