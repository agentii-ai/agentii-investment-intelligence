"""Generate the large performance fixtures used by ``tests/test_office_perf.py``.

The fixtures are deliberately not committed (a 24 MB workbook and a 66-workbook
corpus do not belong in git). This script makes the budget run reproducible:

    python scripts/office/perf_fixtures.py --out /tmp/agentii-perf
    AGENTII_PERF_FIXTURES=/tmp/agentii-perf .venv/bin/python -m pytest tests/test_office_perf.py

Every fixture is synthetic; no client or vendor content is used.
"""
from __future__ import annotations

import argparse
import secrets
import shutil
from pathlib import Path

import openpyxl
from pptx import Presentation
from pptx.util import Inches


def build_large_workbook(path: Path, *, rows: int = 210_000, columns: int = 8) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = openpyxl.Workbook(write_only=True)
    sheet = workbook.create_sheet("Data")
    sheet.append([f"Col{index}" for index in range(columns)])
    for _ in range(rows):
        sheet.append([secrets.token_hex(8) for _ in range(columns)])
    workbook.save(path)
    return path


def build_ten_sheet_model(path: Path, *, sheets: int = 10, rows: int = 500) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = openpyxl.Workbook(write_only=True)
    for index in range(sheets):
        sheet = workbook.create_sheet(f"Sheet{index + 1}")
        sheet.append(["Item", "Value", "Growth"])
        for row in range(rows):
            sheet.append([f"Item {row}", row * 10, f"=B{row + 2}*1.05"])
    workbook.save(path)
    return path


def build_twenty_slide_deck(path: Path, *, slides: int = 20) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    presentation = Presentation()
    for index in range(slides):
        slide = presentation.slides.add_slide(presentation.slide_layouts[5])
        slide.shapes.title.text = f"Slide {index + 1}: A clear action title"
        box = slide.shapes.add_textbox(Inches(1), Inches(1.5), Inches(8), Inches(3))
        box.text_frame.text = "Supporting exhibit and analysis. Source: Agentii model."
    presentation.save(path)
    return path


def build_corpus(directory: Path, *, count: int = 66) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        target = directory / f"model-{index:02d}.xlsx"
        if target.exists():
            continue
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.title = "Model"
        sheet["A1"] = "Item"
        sheet["B1"] = "Value"
        for row in range(2, 202):
            sheet[f"A{row}"] = f"Item {row}"
            sheet[f"B{row}"] = row * 10
        workbook.save(target)
        workbook.close()
    return directory


def generate(root: str | Path) -> dict[str, str]:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    return {
        "workbook-24mb.xlsx": str(build_large_workbook(root / "workbook-24mb.xlsx")),
        "model-10-sheets.xlsx": str(build_ten_sheet_model(root / "model-10-sheets.xlsx")),
        "deck-20-slides.pptx": str(build_twenty_slide_deck(root / "deck-20-slides.pptx")),
        "corpus": str(build_corpus(root / "corpus")),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="/tmp/agentii-perf", help="fixture directory")
    parser.add_argument("--clean", action="store_true", help="remove the directory first")
    args = parser.parse_args(argv)
    if args.clean:
        shutil.rmtree(args.out, ignore_errors=True)
    paths = generate(args.out)
    for name, location in paths.items():
        print(f"{name}: {location}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
