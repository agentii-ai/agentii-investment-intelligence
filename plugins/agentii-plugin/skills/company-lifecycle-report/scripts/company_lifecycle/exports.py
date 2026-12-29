"""Deterministic artifact serialization: report.json, CSVs, blank template (T034 / FR-020)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from . import config
from .assemble import EVENT_FIELDS

TEMPLATE_PATH = config.BIOTECH_STOCK_REVIEW_DIR / "新公司空白数据.json"

EVENT_CSV_COLUMNS = list(EVENT_FIELDS) + ["evidence_source_kind", "evidence_field", "evidence_value",
                                          "evidence_locator", "evidence_quote"]
PENDING_CSV_COLUMNS = ["type", "ticker", "event_id", "field", "detail"]
MATRIX_CSV_COLUMNS = ["program", "drug", "indication", "route", "application", "cross_section",
                      "date", "state", "flags", "decisions"]


def dump_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_json(path: str | Path, obj: Any) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dump_json(obj), encoding="utf-8")
    return p


def _write_csv(path: str | Path, columns: list[str], rows: list[list[Any]]) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow(["" if v is None else v for v in row])
    return p


def write_events_csv(path: str | Path, events: list[dict]) -> Path:
    rows = []
    for ev in events:
        evi = ev.get("evidence") or {}
        rows.append([ev.get(f) for f in EVENT_FIELDS] + [
            evi.get("source_kind", ""), evi.get("field", ""), evi.get("value", ""),
            evi.get("locator", ""), evi.get("quote", ""),
        ])
    return _write_csv(path, EVENT_CSV_COLUMNS, rows)


def write_pending_csv(path: str | Path, pending: list[dict]) -> Path:
    rows = [[p.get(c, "") for c in PENDING_CSV_COLUMNS] for p in pending]
    return _write_csv(path, PENDING_CSV_COLUMNS, rows)


def write_matrix_csv(path: str | Path, matrix: list[dict]) -> Path:
    rows = []
    for prog in matrix:
        for cell in prog.get("cross_sections") or []:
            flags = "; ".join(cell.get("flags") or [])
            decisions = "; ".join(
                f"{d.get('outcome')} {d.get('date')} {d.get('application')}".strip()
                for d in (cell.get("decisions") or [])
            )
            rows.append([
                prog.get("program", ""), prog.get("drug", ""), prog.get("indication", ""),
                prog.get("route", ""), prog.get("application", ""), cell.get("key", ""),
                cell.get("date", ""), cell.get("state", ""), flags, decisions,
            ])
    return _write_csv(path, MATRIX_CSV_COLUMNS, rows)


def write_template(path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(TEMPLATE_PATH.read_bytes())
    return p


def write_company_bundle(out_dir: str | Path, ticker: str, report: dict, pending: list[dict],
                         report_html: str) -> list[Path]:
    """Write the complete per-company deliverable set."""
    tdir = Path(out_dir) / ticker
    written: list[Path] = []
    written.append(write_json(tdir / "report.json", report))
    html_path = tdir / "report.html"
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(report_html, encoding="utf-8")
    written.append(html_path)
    written.append(write_matrix_csv(tdir / "pipeline-matrix.csv", report.get("pipeline_matrix") or []))
    written.append(write_events_csv(tdir / "events.csv", report.get("events") or []))
    written.append(write_pending_csv(tdir / "pending-verification.csv", pending))
    written.append(write_template(tdir / "template.json"))
    return written
