"""Performance budgets (SC-0xx). Skipped unless the large fixtures exist.

Budgets are declared here so a fixture run is a single command, never an implicit
slow test in CI.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

pytestmark = [pytest.mark.office, pytest.mark.benchmark]

BUDGETS = {
    "workbook_24mb_seconds": 60,
    "corpus_66_workbooks_seconds": 120,
    "model_10_sheets_seconds": 60,
    "deck_20_slides_seconds": 120,
    "parallel_builds_seconds": 120,
}


def _fixture(name: str) -> Path | None:
    env = os.environ.get("AGENTII_PERF_FIXTURES")
    root = Path(env) if env else Path(__file__).resolve().parent / "fixtures" / "office" / "perf"
    candidate = root / name
    return candidate if candidate.exists() else None


def _skip_unless(name: str) -> Path:
    fixture = _fixture(name)
    if fixture is None:
        pytest.skip(f"perf fixture absent: {name}")
    return fixture


def test_24mb_workbook_budget():
    fixture = _skip_unless("workbook-24mb.xlsx")
    from office.xlsx_index import index_workbook

    started = time.monotonic()
    index_workbook(fixture, max_cells=50_000)
    assert time.monotonic() - started < BUDGETS["workbook_24mb_seconds"]


def test_66_workbook_corpus_budget():
    fixture = _skip_unless("corpus")
    from office.xlsx_index import index_workbook

    workbooks = sorted(fixture.glob("*.xlsx"))
    started = time.monotonic()
    for workbook in workbooks:
        index_workbook(workbook, max_cells=5_000)
    assert time.monotonic() - started < BUDGETS["corpus_66_workbooks_seconds"]


def test_10_sheet_model_budget():
    fixture = _skip_unless("model-10-sheets.xlsx")
    from office.xlsx_index import index_workbook

    started = time.monotonic()
    index_workbook(fixture, max_cells=50_000)
    assert time.monotonic() - started < BUDGETS["model_10_sheets_seconds"]


def test_20_slide_deck_budget():
    fixture = _skip_unless("deck-20-slides.pptx")
    from office.pptx_check import structural_report

    started = time.monotonic()
    structural_report(fixture)
    assert time.monotonic() - started < BUDGETS["deck_20_slides_seconds"]


def test_ten_parallel_isolated_builds(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from office import xlsx_build

    fixture = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "3-statement.json"
    started = time.monotonic()

    def build(index):
        return xlsx_build.build_workbook(
            spec_path=fixture, out_path=tmp_path / f"parallel-{index}.xlsx"
        )

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(build, range(10)))
    assert all(result["ok"] for result in results)
    assert len({result["artifact"] for result in results}) == 10
    assert time.monotonic() - started < BUDGETS["parallel_builds_seconds"]


def test_deterministic_rerun_excluding_timestamps(tmp_path):
    import openpyxl

    from office import xlsx_build

    fixture = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "3-statement.json"
    first = xlsx_build.build_workbook(spec_path=fixture, out_path=tmp_path / "a.xlsx")
    second = xlsx_build.build_workbook(spec_path=fixture, out_path=tmp_path / "b.xlsx")
    left = openpyxl.load_workbook(first["artifact"])
    right = openpyxl.load_workbook(second["artifact"])
    assert left.sheetnames == right.sheetnames
    assert set(left.defined_names) == set(right.defined_names)
    for sheet in left.sheetnames:
        for row in left[sheet].iter_rows():
            for cell in row:
                if sheet == "Cover" and cell.column == 2 and left[sheet].cell(row=cell.row, column=1).value == "Built":
                    continue
                assert cell.value == right[sheet][cell.coordinate].value, f"{sheet}!{cell.coordinate}"
    left.close()
    right.close()
