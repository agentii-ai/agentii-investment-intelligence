"""Measure 072-vs-073 render parity on the shared slide plan (SC-026, T201).

Builds the deck and the 072 HTML from the same plan, renders both with the real
renderers, and records the per-slide similarity. The evidence file is the release
artifact; a missing Chrome or LibreOffice is recorded as `not_run`, never a pass.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import design_parity
from .paths import kit_root

DEFAULT_SPEC = "tests/fixtures/office/slide-plans/pitch-12.json"
DEFAULT_MODEL = "tests/fixtures/office/workbooks/deck-model.xlsx"


def run(out_dir: str | Path, gate_path: str | Path) -> dict:
    spec = kit_root() / DEFAULT_SPEC
    model = kit_root() / DEFAULT_MODEL
    result = design_parity.measure_spec_parity(spec, model, out_dir)
    record = {
        "gate": "O-parity",
        "spec": DEFAULT_SPEC,
        "model": DEFAULT_MODEL,
        "threshold": design_parity.CROSS_FORMAT_THRESHOLD,
        "status": result.get("status"),
        "reason": result.get("reason"),
        "spec_hash": result.get("spec_hash"),
        "deck_hash": result.get("deck_hash"),
        "template": result.get("template"),
        "tokens_version": result.get("tokens_version"),
        "slide_count": result.get("slide_count"),
        "comparison": result.get("comparison"),
        "ok": bool(result.get("status") == "rendered" and result.get("ok")),
    }
    destination = Path(gate_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=".office/parity")
    parser.add_argument("--gate", default="tests/fixtures/office/gates/gate-o-parity.json")
    args = parser.parse_args(argv)
    record = run(args.out, args.gate)
    print(json.dumps(record, indent=2))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
