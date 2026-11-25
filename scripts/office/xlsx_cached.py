"""Inject recalculated values into the delivered openpyxl package (FR-029).

The delivered workbook is the openpyxl package so that charts and formatting stay
byte-stable. openpyxl never writes cached formula results, so a reader that does
not recalculate (a previewer, an agent using ``data_only=True``, a downstream
parser) sees blank formula cells. This module copies the values computed by the
LibreOffice verification copy back into the delivered package at the XML level,
leaving every formula and chart part untouched.
"""
from __future__ import annotations

import datetime as dt
import posixpath
import zipfile
from pathlib import Path

import openpyxl
from lxml import etree

from .paths import GateError

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
SML = f"{{{MAIN}}}"

ERROR_LITERALS = {"#DIV/0!", "#REF!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!", "#SPILL!", "#CALC!"}


def _sheet_paths(archive: zipfile.ZipFile) -> dict[str, str]:
    """Map sheet name to its worksheet part path."""
    workbook = etree.fromstring(archive.read("xl/workbook.xml"))
    rels = etree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    targets = {
        relation.get("Id"): relation.get("Target")
        for relation in rels.findall(f"{{{REL}}}Relationship")
    }
    paths: dict[str, str] = {}
    for sheet in workbook.findall(f".//{SML}sheet"):
        name = sheet.get("name")
        relation_id = sheet.get(f"{{{OFFICE_REL}}}id")
        target = targets.get(relation_id)
        if not name or not target:
            continue
        target = target.lstrip("/")
        if not target.startswith("xl/"):
            target = posixpath.normpath(posixpath.join("xl", target))
        paths[name] = target
    return paths


def _recalculated_values(path: Path) -> dict[tuple[str, str], object]:
    workbook = openpyxl.load_workbook(path, data_only=True)
    values: dict[tuple[str, str], object] = {}
    for worksheet in workbook.worksheets:
        for row in worksheet.iter_rows():
            for cell in row:
                if cell.value is not None:
                    values[(worksheet.title, cell.coordinate)] = cell.value
    workbook.close()
    return values


def _force_recalculate_on_load(data: bytes) -> bytes:
    """Ask Excel to recalculate on open even if the user's calc mode is manual."""
    root = etree.fromstring(data)
    calc = root.find(f"{SML}calcPr")
    if calc is None:
        calc = etree.SubElement(root, f"{SML}calcPr")
    calc.set("fullCalcOnLoad", "1")
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _inject_sheet(
    data: bytes,
    sheet_name: str,
    values: dict[tuple[str, str], object],
) -> tuple[bytes, int, list[str]]:
    root = etree.fromstring(data)
    injected = 0
    missing: list[str] = []
    for cell in root.iter(f"{SML}c"):
        if cell.find(f"{SML}f") is None:
            continue
        coordinate = cell.get("r")
        if not coordinate:
            continue
        value = values.get((sheet_name, coordinate))
        if value is None:
            missing.append(f"{sheet_name}!{coordinate}")
            continue
        for child in list(cell):
            if child.tag in {f"{SML}v", f"{SML}is"}:
                cell.remove(child)
        if isinstance(value, bool):
            cell.set("t", "b")
            text = "1" if value else "0"
        elif isinstance(value, (int, float)):
            cell.attrib.pop("t", None)
            text = repr(value)
        elif isinstance(value, (dt.datetime, dt.date, dt.time)):
            from openpyxl.utils.datetime import to_excel

            cell.attrib.pop("t", None)
            text = repr(to_excel(value))
        elif isinstance(value, str):
            if value in ERROR_LITERALS:
                cell.set("t", "e")
            else:
                cell.set("t", "str")
            text = value
        else:
            cell.set("t", "str")
            text = str(value)
        node = etree.SubElement(cell, f"{SML}v")
        node.text = text
        injected += 1
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True), injected, missing


def strip_formula_caches(artifact: str | Path) -> int:
    """Remove cached results from formula cells so a recalculation must run.

    LibreOffice honours ``fullCalcOnLoad`` less reliably when a formula already
    carries a cached ``<v>``. The verification copy is stripped before recalc;
    the delivered package is untouched until fresh values are injected.
    """
    artifact = Path(artifact)
    if not artifact.is_file():
        raise GateError(f"workbook not found: {artifact}")
    temporary = artifact.with_name(artifact.name + ".strip.tmp")
    stripped = 0
    try:
        with zipfile.ZipFile(artifact) as source, zipfile.ZipFile(
            temporary, "w", zipfile.ZIP_DEFLATED
        ) as target:
            sheet_paths = set(_sheet_paths(source).values())
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename in sheet_paths:
                    root = etree.fromstring(data)
                    for cell in root.iter(f"{SML}c"):
                        if cell.find(f"{SML}f") is None:
                            continue
                        for child in list(cell):
                            if child.tag in {f"{SML}v", f"{SML}is"}:
                                cell.remove(child)
                        cell.attrib.pop("t", None)
                        stripped += 1
                    data = etree.tostring(
                        root, xml_declaration=True, encoding="UTF-8", standalone=True
                    )
                target.writestr(item, data)
        temporary.replace(artifact)
    finally:
        if temporary.exists():
            temporary.unlink()
    return stripped


def inject_cached_values(artifact: str | Path, recalculated: str | Path) -> dict:
    """Copy cached results from ``recalculated`` into ``artifact`` in place.

    Returns ``{"injected": n, "missing": [Sheet!Cell, ...]}``. Missing cells are
    formulas the recalculation engine could not evaluate; they stay formula-only
    and are surfaced by the caller.
    """
    artifact = Path(artifact)
    recalculated = Path(recalculated)
    if not artifact.is_file() or not recalculated.is_file():
        raise GateError("cached-value injection needs both the artifact and a recalculated copy")
    values = _recalculated_values(recalculated)
    temporary = artifact.with_name(artifact.name + ".cached.tmp")
    injected = 0
    missing: list[str] = []
    try:
        with zipfile.ZipFile(artifact) as source, zipfile.ZipFile(
            temporary, "w", zipfile.ZIP_DEFLATED
        ) as target:
            sheet_paths = _sheet_paths(source)
            by_path = {path: name for name, path in sheet_paths.items()}
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename in by_path:
                    data, count, absent = _inject_sheet(data, by_path[item.filename], values)
                    injected += count
                    missing.extend(absent)
                elif item.filename == "xl/workbook.xml":
                    data = _force_recalculate_on_load(data)
                target.writestr(item, data)
        temporary.replace(artifact)
    finally:
        if temporary.exists():
            temporary.unlink()
    return {"injected": injected, "missing": sorted(set(missing))}
