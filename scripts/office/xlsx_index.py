"""Bounded, non-mutating workbook index (FR-010–FR-019, FR-095).

Two passes: formula text first, cached values second. The source is never saved.
Every read is bounded by `max_cells`; an oversized workbook is truncated and the
budget is reported, never silently scanned forever.
"""
from __future__ import annotations

import hashlib
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

import openpyxl

from lxml import etree

from .paths import UsageError

CELL_REF = re.compile(r"(?:(?:'([^']+)'|([A-Za-z0-9_.]+))!)?\$?([A-Z]{1,3})\$?(\d+)")
UNSUPPORTED_PARTS = {
    "xl/slicers/": "slicer",
    "xl/pivotTables/": "pivot table",
    "xl/pivotCache/": "pivot cache",
    "xl/externalLinks/": "external link",
}
# Drawings hold charts (supported) as well as text boxes/shapes (unsupported for a
# blind edit). Only a real shape element makes the drawing unsupported.
DRAWING_NS = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
ROLE_GUESSES = {
    "cover": "cover",
    "inputs": "inputs",
    "assumptions": "inputs",
    "checks": "checks",
    "sources": "sources",
    "audit": "audit",
    "dashboard": "dashboard",
    "chart": "chart",
    "charts": "chart",
}


def _formula_references(formula: str, home: str) -> list[str]:
    refs = []
    for match in CELL_REF.finditer(formula or ""):
        sheet = match.group(1) or match.group(2) or home
        refs.append(f"{sheet}!{match.group(3)}{match.group(4)}")
    return refs


def _inventory(path: Path) -> dict:
    inventory = {
        "macros": False,
        "external_links": [],
        "charts": 0,
        "images": 0,
        "comments": 0,
        "pivot_tables": 0,
        "slicers": 0,
        "shapes": 0,
        "unsupported": [],
    }
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            drawing_xml = {
                name: archive.read(name)
                for name in names
                if name.startswith("xl/drawings/") and name.endswith(".xml")
            }
    except (OSError, zipfile.BadZipFile) as exc:
        raise UsageError(f"workbook cannot be opened: {exc}") from exc
    inventory["macros"] = any(name.startswith("xl/vbaProject") for name in names)
    inventory["charts"] = len([name for name in names if re.match(r"xl/charts/chart\d+\.xml$", name)])
    inventory["images"] = len([name for name in names if name.startswith("xl/media/")])
    inventory["comments"] = len([name for name in names if re.match(r"xl/comments\d+\.xml$", name)])
    inventory["pivot_tables"] = len([name for name in names if name.startswith("xl/pivotTables/")])
    inventory["slicers"] = len([name for name in names if name.startswith("xl/slicers/")])
    inventory["shapes"] = len([name for name in names if name.startswith("xl/drawings/")])
    inventory["external_links"] = [name for name in names if name.startswith("xl/externalLinks/")]
    for prefix, label in UNSUPPORTED_PARTS.items():
        if any(name.startswith(prefix) for name in names):
            inventory["unsupported"].append(label)
    drawing_shapes = 0
    for payload in drawing_xml.values():
        try:
            root = etree.fromstring(payload)
        except etree.XMLSyntaxError:
            continue
        drawing_shapes += len(root.findall(f".//{{{DRAWING_NS}}}sp")) + len(
            root.findall(f".//{{{DRAWING_NS}}}cxnSp")
        )
    inventory["shapes"] = drawing_shapes
    if drawing_shapes:
        inventory["unsupported"].append("drawing/shape")
    return inventory


def _chart_title(chart) -> str:
    title = getattr(chart, "title", None)
    if title is None:
        return ""
    try:
        paragraphs = title.tx.rich.p
        return " ".join(
            run.text for paragraph in paragraphs for run in paragraph.r if run.text
        )
    except AttributeError:
        return ""


def _chart_ranges(chart) -> list[str]:
    ranges: list[str] = []
    for series in getattr(chart, "series", []):
        for attribute in ("val", "cat"):
            source = getattr(series, attribute, None)
            reference = getattr(getattr(source, "numRef", None), "f", None)
            if reference is None:
                reference = getattr(getattr(source, "strRef", None), "f", None)
            if reference:
                ranges.append(reference)
    return ranges


def _table_summary(table) -> dict:
    match = re.match(r"\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)", str(table.ref))
    rows = (int(match.group(4)) - int(match.group(2))) if match else 0
    return {
        "range": str(table.ref),
        "headers": [column.name for column in table.tableColumns],
        "row_count": max(rows, 0),
        "column_types": [],
        "has_totals": bool(getattr(table, "totalsRowCount", 0) or getattr(table, "totalsRowShown", False)),
    }


def _conditional_summary(worksheet) -> list[dict]:
    summary = []
    for conditional in worksheet.conditional_formatting:
        for rule in conditional.rules:
            summary.append(
                {
                    "range": str(conditional.sqref),
                    "rule_type": getattr(rule, "type", None),
                    "priority": getattr(rule, "priority", None),
                }
            )
    return summary


def _validation_summary(worksheet) -> list[dict]:
    return [
        {
            "range": str(validation.sqref),
            "type": validation.type,
            "formula1": validation.formula1,
            "formula2": validation.formula2,
        }
        for validation in worksheet.data_validations.dataValidation
    ]


@dataclass
class IndexBudget:
    max_cells: int = 20000
    cells_read: int = 0
    sheets_read: int = 0
    truncated: bool = False

    def consume(self) -> bool:
        if self.cells_read >= self.max_cells:
            self.truncated = True
            return False
        self.cells_read += 1
        return True


def index_workbook(path: str | Path, *, ranges: list[str] | None = None, max_cells: int = 20000) -> dict:
    path = Path(path)
    if not path.is_file():
        raise UsageError(f"workbook not found: {path}")
    if max_cells <= 0:
        raise UsageError("max_cells must be positive")
    try:
        formulas = openpyxl.load_workbook(path, data_only=False, keep_vba=path.suffix.lower() == ".xlsm")
        values = openpyxl.load_workbook(path, data_only=True)
    except Exception as exc:
        raise UsageError(f"workbook cannot be opened: {exc}") from exc

    budget = IndexBudget(max_cells=max_cells)
    requested = _parse_ranges(ranges) if ranges else None
    sheet_rows = []
    cell_index: dict[str, dict] = {}
    precedents: dict[str, list[str]] = {}
    dependents: dict[str, list[str]] = {}
    inputs: list[str] = []
    output_candidates: set[str] = set()

    for position, worksheet in enumerate(formulas.worksheets, start=1):
        budget.sheets_read += 1
        if requested and worksheet.title not in requested:
            continue
        wanted = requested.get(worksheet.title) if requested else None
        merged = [str(cell_range) for cell_range in worksheet.merged_cells.ranges]
        charts = [
            {
                "id": f"chart{number}",
                "type": type(chart).__name__,
                "title": _chart_title(chart),
                "ranges": _chart_ranges(chart),
                "series_count": len(getattr(chart, "series", [])),
            }
            for number, chart in enumerate(getattr(worksheet, "_charts", []), start=1)
        ]
        sheet_info = {
            "name": worksheet.title,
            "index": position,
            "hidden": worksheet.sheet_state,
            "role": ROLE_GUESSES.get(worksheet.title.lower(), "unknown"),
            "dimensions": {"rows": worksheet.max_row, "columns": worksheet.max_column},
            "dimensions_range": worksheet.dimensions,
            "used_range": worksheet.dimensions,
            "max_row": worksheet.max_row,
            "max_column": worksheet.max_column,
            "frozen_panes": str(worksheet.freeze_panes) if worksheet.freeze_panes else None,
            "tab_color": worksheet.sheet_properties.tabColor.rgb if worksheet.sheet_properties.tabColor else None,
            "merged": merged,
            "merged_ranges": list(merged),
            "tables": [_table_summary(table) for table in worksheet.tables.values()],
            "table_names": list(worksheet.tables.keys()),
            "validations": [str(validation.sqref) for validation in worksheet.data_validations.dataValidation],
            "data_validations": _validation_summary(worksheet),
            "conditional_formats": _conditional_summary(worksheet),
            "charts": charts,
            "chart_count": len(charts),
            "images": len(worksheet._images),
            "images_shapes": [
                {"kind": "image", "anchor": str(getattr(image, "anchor", "")), "name": ""}
                for image in worksheet._images
            ],
            "protection": {
                "sheet_protected": bool(worksheet.protection.sheet),
                "workbook_protected": bool(getattr(formulas.security, "lockStructure", False)),
            },
            "comments": [],
            "comment_count": 0,
            "formulas": [],
            "styles": {"fonts": set(), "number_formats": set(), "fills": set(), "borders": set()},
            "rows": [],
        }
        for row in worksheet.iter_rows():
            for cell in row:
                if cell.comment:
                    sheet_info["comments"].append(
                        {
                            "cell": cell.coordinate,
                            "author": cell.comment.author,
                            "text": cell.comment.text,
                            "date": None,
                            "resolved": False,
                        }
                    )
                if cell.value is None:
                    continue
                if wanted and cell.coordinate not in wanted:
                    continue
                if not budget.consume():
                    break
                value_cell = values[worksheet.title][cell.coordinate]
                ref = f"{worksheet.title}!{cell.coordinate}"
                formula = cell.value if isinstance(cell.value, str) and cell.value.startswith("=") else None
                cached = value_cell.value
                colour = cell.font.color.rgb if cell.font and cell.font.color else None
                entry = {
                    "ref": ref,
                    "formula": formula,
                    "value": cached if formula else cell.value,
                    "number_format": cell.number_format,
                    "font_color": colour,
                    "comment": cell.comment.text if cell.comment else None,
                }
                if formula:
                    refs = _formula_references(formula, worksheet.title)
                    precedents[ref] = refs
                    for precedent in refs:
                        dependents.setdefault(precedent, []).append(ref)
                        if not precedent.startswith(f"{worksheet.title}!"):
                            output_candidates.add(precedent)
                elif isinstance(cell.value, (int, float)) and colour and str(colour).endswith("0000FF"):
                    inputs.append(ref)
                styles = sheet_info["styles"]
                if cell.font and cell.font.name:
                    styles["fonts"].add(f"{cell.font.name} {cell.font.size or ''}".strip())
                styles["number_formats"].add(cell.number_format)
                if cell.fill and cell.fill.patternType:
                    styles["fills"].add(str(cell.fill.fgColor.rgb))
                borders = {
                    side.style
                    for side in (cell.border.left, cell.border.right, cell.border.top, cell.border.bottom)
                    if side and side.style
                }
                styles["borders"].update(borders)
                cell_index[ref] = entry
                sheet_info["rows"].append(entry)
            if budget.truncated:
                break
        sheet_info["comment_count"] = len(sheet_info["comments"])
        sheet_info["styles"] = {key: sorted(value) for key, value in sheet_info["styles"].items()}
        sheet_rows.append(sheet_info)
        if budget.truncated:
            break

    named_ranges = {}
    for name, definition in formulas.defined_names.items():
        try:
            destinations = [f"{sheet}!{coord}" for sheet, coord in definition.destinations]
        except Exception:
            destinations = []
        named_ranges[name] = {
            "attr_text": definition.attr_text,
            "destinations": destinations,
            "scope": "workbook" if getattr(definition, "localSheetId", None) is None else "sheet",
            "ref": definition.attr_text,
            "kind": "defined_name",
        }

    source_notes = [
        {"ref": ref, "note": entry["comment"]}
        for ref, entry in cell_index.items()
        if entry.get("comment") and re.search(r"source|10-K|10-Q|publication|as of", entry["comment"], re.I)
    ]

    inventory = _inventory(path)
    for sheet_info in sheet_rows:
        prefix = f"{sheet_info['name']}!"
        sheet_info["formulas"] = [
            {
                "cell": ref[len(prefix):],
                "formula": entry["formula"],
                "cached_value": entry["value"],
                "precedents": precedents.get(ref, []),
                "dependents": dependents.get(ref, []),
            }
            for ref, entry in cell_index.items()
            if ref.startswith(prefix) and entry["formula"]
        ]
    properties = formulas.properties
    file_metadata = {
        "created": properties.created.isoformat() if properties.created else None,
        "modified": properties.modified.isoformat() if properties.modified else None,
        "author": properties.creator,
        "application": getattr(properties, "application", "openpyxl") or "openpyxl",
    }
    read_budget = {
        "max_cells": budget.max_cells,
        "cells_read": budget.cells_read,
        "sheets_read": budget.sheets_read,
        "ranges_requested": list(ranges or []),
        "truncated": budget.truncated,
    }
    result = {
        "path": path.name,
        "file_hash": hashlib.sha256(path.read_bytes()).hexdigest(),
        "file_metadata": file_metadata,
        "workbook": {
            "path": path.name,
            "sheet_count": len(formulas.sheetnames),
            "sheets": formulas.sheetnames,
            "defined_names": len(named_ranges),
            "macros": inventory["macros"],
            "external_links": inventory["external_links"],
            "charts": inventory["charts"],
            "images": inventory["images"],
            "unsupported": inventory["unsupported"],
        },
        "sheets": sheet_rows,
        "cells": cell_index,
        "named_ranges": named_ranges,
        "external_links": [{"target": target, "cells": []} for target in inventory["external_links"]],
        "macros": {
            "present": inventory["macros"],
            "vba_preserved": bool(inventory["macros"] and path.suffix.lower() == ".xlsm"),
        },
        "features": {
            "unsupported": [
                {"kind": label, "sheet": "", "anchor": ""} for label in inventory["unsupported"]
            ]
        },
        "map": {
            "inputs": sorted(set(inputs)),
            "formulas": sorted(precedents),
            "outputs": sorted(output_candidates),
            "formula_count": len(precedents),
            "input_count": len(set(inputs)),
        },
        "precedents": precedents,
        "dependents": dependents,
        "source_notes": source_notes,
        "budget": read_budget,
        "read_budget": dict(read_budget),
    }
    formulas.close()
    values.close()
    return result


def _parse_ranges(ranges: list[str]) -> dict[str, set[str] | None]:
    requested: dict[str, set[str] | None] = {}
    for item in ranges:
        if "!" not in item:
            raise UsageError(f"range is not sheet-qualified: {item}")
        sheet, cells = item.rsplit("!", 1)
        sheet = sheet.strip("'")
        if cells in {"", "*"}:
            requested[sheet] = None
            continue
        cells = cells.replace("$", "")
        if ":" in cells:
            from openpyxl.utils import range_boundaries
            from openpyxl.utils.cell import get_column_letter

            min_col, min_row, max_col, max_row = range_boundaries(cells)
            wanted = requested.setdefault(sheet, set())
            if wanted is None:
                continue
            for row in range(min_row, max_row + 1):
                for col in range(min_col, max_col + 1):
                    wanted.add(f"{get_column_letter(col)}{row}")
        else:
            wanted = requested.setdefault(sheet, set())
            if wanted is not None:
                wanted.add(cells)
    return requested


def dependents_of(index: Mapping, cell_ref: str) -> list[str]:
    return list(index.get("dependents", {}).get(cell_ref, []))


def unsupported_features(index: Mapping) -> list[str]:
    return list(index.get("workbook", {}).get("unsupported", []))
