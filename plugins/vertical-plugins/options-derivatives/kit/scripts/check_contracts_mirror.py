#!/usr/bin/env python3
"""check_contracts_mirror.py — spec 072 T001.

The seven 072 contracts live in the parent repo under
`specs/072-professional-report-generation/contracts/` and are mirrored into this
kit's `contracts/` so the runtime never depends on a parent checkout. A mirror
that drifts is the same defect as a template that claims a computation it does
not do: the copy looks authoritative and is not. This script compares the two
sets byte-for-byte and exits 1 on any difference (or a missing file).

Usage:
    python3 scripts/check_contracts_mirror.py [--spec-dir PATH]

Exit codes: 0 identical · 1 drift or missing file · 2 spec dir not found.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SPEC = ROOT.parent / "specs" / "072-professional-report-generation" / "contracts"
NAMES = (
    "report-type.schema.json",
    "report-manifest.schema.json",
    "slide-plan.schema.json",
    "report-html.md",
    "deck-html.md",
    "report-cli.md",
    "report-provenance.md",
    "view-page-citations.md",
)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(spec_dir: Path) -> list[str]:
    problems: list[str] = []
    if not spec_dir.is_dir():
        return [f"spec contracts dir not found: {spec_dir}"]
    for name in NAMES:
        src = spec_dir / name
        dst = ROOT / "contracts" / name
        if not src.is_file():
            problems.append(f"missing source contract: {src}")
            continue
        if not dst.is_file():
            problems.append(f"missing kit mirror: {dst}")
            continue
        if _digest(src) != _digest(dst):
            problems.append(
                f"contract drift: {name} — {src} and {dst} are not byte-identical")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec-dir", default=str(DEFAULT_SPEC))
    args = ap.parse_args(argv)
    spec_dir = Path(args.spec_dir)
    if not spec_dir.is_dir():
        print(f"spec contracts dir not found: {spec_dir}", file=sys.stderr)
        return 2
    problems = check(spec_dir)
    if problems:
        print("contract mirror FAILED:\n- " + "\n- ".join(problems), file=sys.stderr)
        return 1
    print(f"contract mirror OK ({len(NAMES)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
