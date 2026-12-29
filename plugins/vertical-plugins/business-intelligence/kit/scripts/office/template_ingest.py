"""Template ingestion for decks and workbooks (FR-022–FR-029, FR-070).

A template is profiled before use: layouts/placeholders/theme for decks; zones,
formats, names, checks and wiring conventions for workbooks. An unprofiled template
is refused rather than silently substituted.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Mapping

import openpyxl
from lxml import etree
from pptx import Presentation

from .paths import GateError, UsageError
from .template_registry import TemplateProfile

PROFILE_VERSION = "1.0.0"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"


def _theme(package) -> dict:
    try:
        with zipfile.ZipFile(package) as archive:
            name = next((item for item in archive.namelist() if item.startswith("ppt/theme/theme") and item.endswith(".xml")), None)
            if not name:
                return {"fonts": {}, "colors": {}}
            root = etree.fromstring(archive.read(name))
    except (OSError, zipfile.BadZipFile, etree.XMLSyntaxError):
        return {"fonts": {}, "colors": {}}
    fonts = {}
    scheme = root.find(f".//{{{A}}}fontScheme")
    if scheme is not None:
        major = scheme.find(f"{{{A}}}majorFont/{{{A}}}latin")
        minor = scheme.find(f"{{{A}}}minorFont/{{{A}}}latin")
        fonts = {"major": major.get("typeface") if major is not None else "", "minor": minor.get("typeface") if minor is not None else ""}
    colors = {}
    color_scheme = root.find(f".//{{{A}}}clrScheme")
    if color_scheme is not None:
        for child in color_scheme:
            value = child.find(f"{{{A}}}srgbClr")
            if value is not None:
                colors[etree.QName(child).localname] = "#" + value.get("val", "000000")
    return {"fonts": fonts, "colors": colors}


def ingest_pptx(path: str | Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise UsageError(f"template not found: {path}")
    try:
        presentation = Presentation(str(path))
    except Exception as exc:
        raise GateError(f"template is not a readable .pptx: {exc}") from exc
    layouts = []
    for layout in presentation.slide_layouts:
        placeholders = []
        for placeholder in layout.placeholders:
            placeholders.append(
                {
                    "idx": placeholder.placeholder_format.idx,
                    "type": str(placeholder.placeholder_format.type),
                    "name": placeholder.name,
                    "x": placeholder.left,
                    "y": placeholder.top,
                    "w": placeholder.width,
                    "h": placeholder.height,
                }
            )
        layouts.append({"name": layout.name, "master": layout.slide_master.name, "placeholders": placeholders})
    try:
        notes_master = len(presentation.notes_master.notes_placeholders)
    except (AttributeError, KeyError):
        notes_master = 0
    assets = 0
    try:
        with zipfile.ZipFile(path) as archive:
            assets = len([name for name in archive.namelist() if name.startswith("ppt/media/")])
    except zipfile.BadZipFile:
        pass
    theme = _theme(path)
    profile = TemplateProfile(
        template_id=path.stem,
        version=PROFILE_VERSION,
        kind="pptx",
        theme_fonts=theme["fonts"],
        palette=list(theme["colors"].values()),
        layouts=[layout["name"] for layout in layouts],
        notes=f"{len(layouts)} layouts, {assets} assets",
    )
    return {
        "kind": "pptx",
        "profile_version": PROFILE_VERSION,
        "layouts": layouts,
        "theme": theme,
        "notes_master_placeholders": notes_master,
        "assets": assets,
        "slide_width": presentation.slide_width,
        "slide_height": presentation.slide_height,
        "profile": profile.to_dict(),
    }


def ingest_xlsx(path: str | Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise UsageError(f"template not found: {path}")
    try:
        workbook = openpyxl.load_workbook(path, data_only=False)
    except Exception as exc:
        raise GateError(f"template is not a readable .xlsx: {exc}") from exc
    sheets = []
    zones = []
    checks = []
    thresholds = []
    formulas = 0
    for worksheet in workbook.worksheets:
        sheet = {
            "name": worksheet.title,
            "role_guess": _role(worksheet.title),
            "dimensions": worksheet.dimensions,
            "frozen_panes": str(worksheet.freeze_panes) if worksheet.freeze_panes else None,
            "tab_color": worksheet.sheet_properties.tabColor.rgb if worksheet.sheet_properties.tabColor else None,
            "number_formats": sorted({cell.number_format for row in worksheet.iter_rows() for cell in row if cell.value is not None})[:20],
        }
        sheets.append(sheet)
        if sheet["role_guess"] != "unknown":
            zones.append(sheet["role_guess"])
        if worksheet.title.lower() == "checks":
            for row in worksheet.iter_rows(min_row=2):
                check_id = row[0].value
                if check_id in (None, "", "Overall"):
                    continue
                formula = row[3].value if len(row) > 3 else None
                checks.append({"id": str(check_id), "formula": formula, "threshold": "TRUE"})
        for row in worksheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formulas += 1
    named_ranges = {name: definition.attr_text for name, definition in workbook.defined_names.items()}
    notes = ""
    try:
        notes = str(workbook.properties.description or "")
    except Exception:
        notes = ""
    workbook.close()
    profile = TemplateProfile(
        template_id=path.stem,
        version=PROFILE_VERSION,
        kind="xlsx",
        theme_fonts={},
        palette=[],
        layouts=[sheet["name"] for sheet in sheets],
        notes=f"{len(sheets)} sheets, {formulas} formulas",
    )
    return {
        "kind": "xlsx",
        "profile_version": PROFILE_VERSION,
        "sheets": sheets,
        "zones": zones,
        "formats": sheets[0]["number_formats"] if sheets else [],
        "named_ranges": named_ranges,
        "checks": checks,
        "thresholds": thresholds,
        "formula_count": formulas,
        "source_note_convention": "Every input carries source id, page/cell, extractor and verified_at",
        "wiring_notes": notes or "Inputs on Inputs; calculations are formulas; cross-sheet values use named ranges",
        "profile": profile.to_dict(),
    }


def _role(name: str) -> str:
    lowered = name.lower()
    mapping = {
        "cover": "cover", "inputs": "inputs", "assumptions": "inputs", "checks": "checks",
        "sources": "sources", "audit": "audit", "model map": "audit", "dashboard": "dashboard",
        "chart": "chart", "charts": "chart",
    }
    return mapping.get(lowered, "statement" if lowered in {"model", "pl", "bs", "cf"} else "unknown")


def ingest_template(path: str | Path, kind: str | None = None) -> dict:
    path = Path(path)
    suffix = path.suffix.lower()
    detected = "pptx" if suffix in {".pptx", ".potx"} else "xlsx" if suffix in {".xlsx", ".xltx", ".xlsm"} else None
    if detected is None:
        raise UsageError(f"unsupported template type: {path.suffix}")
    if kind and kind != detected:
        raise UsageError(f"template is {detected}, expected {kind}")
    return ingest_pptx(path) if detected == "pptx" else ingest_xlsx(path)


def require_profiled(path: str | Path, kind: str | None = None) -> dict:
    profile = ingest_template(path, kind)
    if not profile.get("profile", {}).get("template_id"):
        raise GateError(f"template could not be profiled: {path}")
    return profile
