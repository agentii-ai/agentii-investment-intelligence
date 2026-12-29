"""Rebuild the six vertical pilots and their gates record (T167, H1).

The pilot artifacts are evidence, not hand-maintained samples: this script
regenerates them from the fixture specs and slide plans, verifies every manifest,
and writes `tests/fixtures/office/pilots/gates.json`.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import manifest as mf, pptx_build, xlsx_build
from .paths import kit_root

WORKBOOKS = (
    ("models-and-pitches-3-statement", "3-statement.json"),
    ("quantitative-analysis", "comps.json"),
    ("industry-analysis", "industry-peer.json"),
    ("business-intelligence", "bi-kpi.json"),
    ("equity-research-core", "equity-earnings.json"),
    ("bio-pharm", "bio-pharm-catalyst.json"),
)
DECKS = (
    ("models-and-pitches-pitch-deck", "pitch-12.json"),
    ("equity-research-core-deck", "equity-research-core.json"),
    ("industry-analysis-deck", "industry-peer.json"),
    ("business-intelligence-deck", "business-intelligence.json"),
    ("bio-pharm-deck", "bio-pharm.json"),
)


def build(pilots: str | Path | None = None) -> dict:
    kit = kit_root()
    target = Path(pilots) if pilots else kit / "tests" / "fixtures" / "office" / "pilots"
    target.mkdir(parents=True, exist_ok=True)
    workbooks = kit / "tests" / "fixtures" / "office" / "workbooks"
    plans = kit / "tests" / "fixtures" / "office" / "slide-plans"
    model = workbooks / "deck-model.xlsx"

    artifacts: list[Path] = []
    for name, spec in WORKBOOKS:
        result = xlsx_build.build_workbook(
            spec_path=workbooks / spec,
            out_path=target / f"{name}.xlsx",
            overwrite=True,
        )
        artifacts.append(Path(result["artifact"]))
    for name, plan in DECKS:
        result = pptx_build.build_deck(
            spec_path=plans / plan,
            out_path=target / f"{name}.pptx",
            model_path=model,
            overwrite=True,
        )
        artifacts.append(Path(result["artifact"]))

    records = {}
    for artifact in artifacts:
        manifest = mf.load_manifest(artifact)
        verification = mf.verify_manifest(artifact)
        records[artifact.stem] = {
            "artifact": artifact.name,
            "ok": verification["ok"],
            "gates": verification["gates"],
            "manifest_ok": bool(manifest["template"].get("ingested", False)),
        }
    (target / "gates.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    return {"pilots": len(records), "all_ok": all(item["ok"] for item in records.values()), "records": records}


def main() -> int:
    result = build()
    print(json.dumps({"pilots": result["pilots"], "all_ok": result["all_ok"]}, indent=2))
    return 0 if result["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
