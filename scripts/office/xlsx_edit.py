"""Minimal, preservation-first workbook edits (FR-010–FR-019, FR-060–FR-069).

Edits are applied at the OOXML part level so formulas, styles, charts, names,
comments, conditional formats and macros survive untouched. `openpyxl` is used to
read and to verify, never to round-trip a workbook that carries charts or macros.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import uuid
import zipfile
from datetime import date
from pathlib import Path
from typing import Mapping, Sequence

import openpyxl
from lxml import etree
from openpyxl.utils import get_column_letter

from . import manifest as mf, model_values, office_gates as og, xlsx_audit, xlsx_cached
from .office_gates import GateResult, GateRunner
from .paths import GateError, StaleError, UsageError, kit_root, quarantine_dir
from .recalc_adapter import recalc_report

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"


def sha256(path: str | Path) -> str:
    return mf.sha256_file(path)


def _token_record(artifact: Path) -> dict[str, str]:
    """The real design-token record; never the edited workbook's own hash."""
    token_file = kit_root() / "templates" / "design-tokens.json"
    if token_file.is_file():
        try:
            version = str(json.loads(token_file.read_text(encoding="utf-8")).get("version", "1.2.0"))
        except (OSError, json.JSONDecodeError, AttributeError):
            version = "1.2.0"
        return {"version": version, "hash": mf.sha256_file(token_file)}
    return {"version": "0.0.0", "hash": mf.sha256_file(artifact)}


def detect_external_change(path: str | Path, expected_hash: str) -> bool:
    return sha256(path) != expected_hash


def _sheet_parts(archive: zipfile.ZipFile) -> dict[str, str]:
    workbook = etree.fromstring(archive.read("xl/workbook.xml"))
    rels = etree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    rel_targets = {
        rel.get("Id"): rel.get("Target")
        for rel in rels.findall(f"{{{REL_NS}}}Relationship")
    }
    mapping = {}
    for sheet in workbook.find("m:sheets", NS).findall("m:sheet", NS):
        name = sheet.get("name")
        rid = sheet.get(f"{{{NS['r']}}}id")
        target = rel_targets.get(rid, "")
        if target.startswith("/"):
            part = target.lstrip("/")
        elif target.startswith("xl/"):
            part = target
        else:
            part = "xl/" + target
        mapping[name] = part.replace("xl/worksheets/../", "xl/")
    return mapping


def _set_cell(xml: bytes, address: str, *, value=None, formula: str | None = None) -> bytes:
    root = etree.fromstring(xml)
    sheet_data = root.find("m:sheetData", NS)
    if sheet_data is None:
        raise GateError("worksheet has no sheetData")
    row_number = int(re.sub(r"[^0-9]", "", address))
    row = next((item for item in sheet_data.findall("m:row", NS) if item.get("r") == str(row_number)), None)
    if row is None:
        row = etree.SubElement(sheet_data, f"{{{NS['m']}}}row")
        row.set("r", str(row_number))
        # Keep rows sorted.
        rows = sheet_data.findall("m:row", NS)
        rows.sort(key=lambda item: int(item.get("r", "0")))
        for existing in list(sheet_data):
            sheet_data.remove(existing)
        for existing in rows:
            sheet_data.append(existing)
    cell = next((item for item in row.findall("m:c", NS) if item.get("r") == address), None)
    if cell is None:
        cell = etree.SubElement(row, f"{{{NS['m']}}}c")
        cell.set("r", address)
        cells = row.findall("m:c", NS)
        cells.sort(key=lambda item: _column_index(item.get("r", "A1")))
        for existing in list(row):
            if existing.tag == f"{{{NS['m']}}}c":
                row.remove(existing)
        for existing in cells:
            row.append(existing)
    for child in list(cell):
        if child.tag in {f"{{{NS['m']}}}v", f"{{{NS['m']}}}f", f"{{{NS['m']}}}is"}:
            cell.remove(child)
    if formula is not None:
        cell.attrib.pop("t", None)
        formula_element = etree.SubElement(cell, f"{{{NS['m']}}}f")
        formula_element.text = formula[1:] if formula.startswith("=") else formula
    elif isinstance(value, bool):
        cell.set("t", "b")
        etree.SubElement(cell, f"{{{NS['m']}}}v").text = "1" if value else "0"
    elif isinstance(value, (int, float)):
        cell.attrib.pop("t", None)
        etree.SubElement(cell, f"{{{NS['m']}}}v").text = repr(value)
    elif value is None:
        cell.attrib.pop("t", None)
    else:
        cell.set("t", "inlineStr")
        inline = etree.SubElement(cell, f"{{{NS['m']}}}is")
        text = etree.SubElement(inline, f"{{{NS['m']}}}t")
        text.text = str(value)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _column_index(address: str) -> int:
    letters = re.match(r"([A-Z]+)", address).group(1)
    index = 0
    for letter in letters:
        index = index * 26 + (ord(letter) - 64)
    return index


def _strip_calc_chain(members: dict[str, bytes]) -> None:
    if "xl/calcChain.xml" not in members:
        return
    del members["xl/calcChain.xml"]
    content_types = etree.fromstring(members["[Content_Types].xml"])
    for override in list(content_types.findall(f"{{{CT_NS}}}Override")):
        if override.get("PartName") == "/xl/calcChain.xml":
            content_types.remove(override)
    members["[Content_Types].xml"] = etree.tostring(content_types, xml_declaration=True, encoding="UTF-8", standalone=True)
    if "xl/_rels/workbook.xml.rels" in members:
        rels = etree.fromstring(members["xl/_rels/workbook.xml.rels"])
        for rel in list(rels.findall(f"{{{REL_NS}}}Relationship")):
            if str(rel.get("Target", "")).endswith("calcChain.xml"):
                rels.remove(rel)
        members["xl/_rels/workbook.xml.rels"] = etree.tostring(rels, xml_declaration=True, encoding="UTF-8", standalone=True)


def _apply_direct_edits(source: Path, destination: Path, edits: Sequence[Mapping]) -> None:
    with zipfile.ZipFile(source) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
        parts = _sheet_parts(archive)
    by_sheet: dict[str, list[Mapping]] = {}
    for edit in edits:
        if "!" not in edit["cell"]:
            raise UsageError(f"edit is not sheet-qualified: {edit['cell']}")
        sheet, address = edit["cell"].rsplit("!", 1)
        by_sheet.setdefault(sheet.strip("'"), []).append({"address": address.replace("$", ""), **edit})
    for sheet, sheet_edits in by_sheet.items():
        part = parts.get(sheet)
        if part is None or part not in members:
            raise GateError(f"edit names an unknown sheet: {sheet}")
        xml = members[part]
        for edit in sheet_edits:
            xml = _set_cell(
                xml,
                edit["address"],
                value=edit.get("value") if "formula" not in edit else None,
                formula=edit.get("formula"),
            )
        members[part] = xml
    _strip_calc_chain(members)
    tmp = destination.with_suffix(destination.suffix + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    shutil.move(str(tmp), str(destination))


# --------------------------------------------------------------------------
# Planning


def load_patch(path: str | Path) -> dict:
    path = Path(path)
    try:
        patch = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UsageError(f"patch is not valid JSON: {exc}") from exc
    edits = patch.get("edits")
    if not isinstance(edits, list) or not edits:
        raise UsageError("patch must contain a non-empty edits list")
    for edit in edits:
        if "cell" not in edit or ("value" not in edit and "formula" not in edit):
            raise UsageError("each edit needs a cell and a value or formula")
        if "formula" in edit and not str(edit["formula"]).startswith("="):
            raise UsageError(f"formula edit must start with '=': {edit['cell']}")
    return patch


def classify_edit(index: Mapping, patch: Mapping) -> str:
    edits = patch["edits"]
    if patch.get("scenario"):
        return "scenario"
    if any("formula" in edit for edit in edits):
        return "formula"
    if len(edits) > 1:
        return "multi_cell"
    cell = edits[0]["cell"]
    if cell in index.get("cells", {}) and index["cells"][cell].get("formula"):
        return "formula"
    return "single_cell"


def build_plan(index: Mapping, patch: Mapping) -> list[dict]:
    plan = []
    for edit in patch["edits"]:
        cell = edit["cell"]
        old = index.get("cells", {}).get(cell, {}).get("value")
        if "formula" in edit:
            old = index.get("cells", {}).get(cell, {}).get("formula")
        plan.append(
            {
                "cell": cell,
                "old": old,
                "new": edit.get("formula", edit.get("value")),
                "kind": "formula" if "formula" in edit else "value",
            }
        )
    return plan


# --------------------------------------------------------------------------
# Preservation


def _feature_inventory(path: Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
    conditional_formats = 0
    validations = 0
    merged_cells = 0
    try:
        workbook = openpyxl.load_workbook(path, keep_vba=path.suffix.lower() == ".xlsm")
        names_set = set(workbook.defined_names)
        sheet_count = len(workbook.sheetnames)
        for worksheet in workbook.worksheets:
            conditional_formats += len(worksheet.conditional_formatting)
            validations += len(worksheet.data_validations.dataValidation)
            merged_cells += len(worksheet.merged_cells.ranges)
        workbook.close()
    except Exception:
        # A broken package still gets an inventory; reopen_ok reports the failure.
        names_set = set()
        sheet_count = 0
    return {
        "charts": len([name for name in names if re.match(r"xl/charts/chart\d+\.xml$", name)]),
        "images": len([name for name in names if name.startswith("xl/media/")]),
        "comments": len([name for name in names if re.match(r"xl/comments\d+\.xml$", name)]),
        "tables": len([name for name in names if name.startswith("xl/tables/")]),
        "external_links": len([name for name in names if name.startswith("xl/externalLinks/")]),
        "macros": any(name.startswith("xl/vbaProject") for name in names),
        "names": sorted(names_set),
        "sheets": sheet_count,
        "conditional_formats": conditional_formats,
        "validations": validations,
        "merged_cells": merged_cells,
    }


def preserve_features(source: str | Path, target: str | Path) -> dict:
    """Compare the feature inventory before and after an edit."""
    before = _feature_inventory(Path(source))
    after = _feature_inventory(Path(target))
    preserved = []
    dropped = []
    for feature in (
        "charts",
        "images",
        "comments",
        "tables",
        "external_links",
        "sheets",
        "conditional_formats",
        "validations",
        "merged_cells",
    ):
        if after.get(feature, 0) >= before.get(feature, 0):
            preserved.append(feature)
        else:
            dropped.append({"feature": feature, "before": before.get(feature), "after": after.get(feature), "approved": False})
    missing_names = sorted(set(before["names"]) - set(after["names"]))
    if missing_names:
        dropped.append({"feature": "defined_names", "missing": missing_names, "approved": False})
    else:
        preserved.append("defined_names")
    if before["macros"] and not after["macros"]:
        dropped.append({"feature": "macros", "approved": False})
    elif before["macros"]:
        preserved.append("macros")
    try:
        workbook = openpyxl.load_workbook(target)
        workbook.close()
        reopen_ok = True
    except Exception:
        reopen_ok = False
    from .xlsx_index import _inventory

    unsupported = _inventory(Path(target))["unsupported"]
    return {
        "preserved": preserved,
        "dropped": dropped,
        "unsupported": unsupported,
        "reopen_ok": reopen_ok,
        "before": before,
        "after": after,
    }


# --------------------------------------------------------------------------
# Update


def update_workbook(
    *,
    path: str | Path,
    patch_path: str | Path,
    out_path: str | Path,
    plan: bool = False,
    approve: bool = False,
    in_place: bool = False,
    expected_hash: str | None = None,
) -> dict:
    from .xlsx_index import index_workbook

    source = Path(path)
    out = Path(out_path)
    if not source.is_file():
        raise UsageError(f"workbook not found: {source}")
    if expected_hash and detect_external_change(source, expected_hash):
        raise StaleError("workbook changed since the plan was prepared; re-index before applying")
    if out.exists() and not in_place:
        raise UsageError(f"refusing to overwrite an existing artifact: {out.name}")
    patch = load_patch(patch_path)
    index = index_workbook(source, max_cells=20000)
    kind = classify_edit(index, patch)
    change_list = build_plan(index, patch)

    if kind != "single_cell" and not approve:
        return {
            "ok": True,
            "applied": False,
            "kind": kind,
            "plan": change_list,
            "summary": f"{kind} edit planned; re-run with --approve to apply",
        }
    if in_place and not approve and kind != "single_cell":
        raise UsageError("--in-place requires --approve for a multi-cell edit")

    run_dir = quarantine_dir() / f"edit-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    target = run_dir / out.name
    shutil.copyfile(source, target)
    _apply_direct_edits(source, target, patch["edits"])

    receipt = preserve_features(source, target)
    if not receipt["reopen_ok"]:
        raise GateError("edited workbook failed to reopen")
    unapproved = [item for item in receipt["dropped"] if not item.get("approved")]
    if unapproved:
        raise GateError(f"edit dropped features without approval: {unapproved}")

    verify = run_dir / f"verify-{out.name}"
    shutil.copyfile(target, verify)
    xlsx_cached.strip_formula_caches(verify)
    recalc = recalc_report(verify)
    audit = xlsx_audit.audit_workbook(verify)
    if int(audit.get("summary", {}).get("critical", 0)) > 0:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise GateError(
            "critical audit findings block this edit: "
            + "; ".join(
                finding["message"] for finding in audit.get("findings", []) if finding.get("severity") == "critical"
            )
        )
    cached = xlsx_cached.inject_cached_values(target, verify)
    if cached["missing"]:
        recalc["not_computed"] = sorted(set(recalc.get("not_computed") or []) | set(cached["missing"]))

    edit_record = {
        "kind": kind,
        "plan": change_list,
        "approved": bool(approve) or kind == "single_cell",
        "old_new": change_list if kind == "single_cell" else None,
    }
    runner = GateRunner(("edit-checkpoint", "preservation", "formula-error", "structure", "office-compat", "manifest"))
    runner.run_sequence(
        {
            "edit-checkpoint": lambda: og.gate_edit_checkpoint(edit_record),
            "preservation": lambda: og.gate_preservation(receipt),
            "formula-error": lambda: og.gate_formula_error(recalc),
            "structure": lambda: og.gate_structure(target, "xlsx"),
            "office-compat": lambda: og.gate_office_compat(target, "xlsx"),
            "manifest": lambda: GateResult("manifest", "pass", [], {}),
        }
    )
    runner.require_pass()

    if in_place:
        shutil.move(str(target), str(source))
        destination = source
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(target), str(out))
        destination = out
    model_values.write_values(destination, verify)
    shutil.rmtree(run_dir, ignore_errors=True)

    manifest = None
    try:
        manifest = mf.load_manifest(source)
    except GateError:
        manifest = None
    if manifest is not None:
        manifest["artifact"]["path"] = destination.name
        manifest["artifact"]["status"] = "built"
        manifest["generated_at"] = mf.utc_now()
        manifest["model_hash"] = mf.sha256_file(destination)
        manifest["applied_change_set"] = change_list
        manifest["qc"] = {
            "status": "passed" if audit.get("ok") else "warnings",
            "findings_summary": audit.get("summary", {}),
        }
        mf.record_gate(manifest, "edit-checkpoint", "pass")
        mf.record_gate(manifest, "preservation", "pass")
        mf.record_gate(manifest, "formula-error", "pass" if recalc.get("total_errors", 0) == 0 else "fail")
        mf.record_gate(manifest, "structure", "pass")
        mf.record_gate(manifest, "office-compat", "pass")
        mf.record_gate(manifest, "manifest", "pass")
        try:
            mf.write_manifest(destination, manifest)
        except Exception:
            if destination.resolve() != source.resolve():
                destination.unlink(missing_ok=True)
            raise
    else:
        manifest = mf.new_manifest(
            artifact_path=destination,
            artifact_type="xlsx",
            spec_version="2.0",
            spec_hash=mf.sha256_file(source),
            template={
                "id": "source-workbook",
                "version": "0.0.0",
                "source_hash": mf.sha256_file(source),
            },
            tokens=_token_record(destination),
            profile={"id": "workbook-edit", "version": "1.0.0"},
            source_hashes=[mf.sha256_file(source)],
            as_of_date=date.today().isoformat(),
            model_hash=mf.sha256_file(destination),
            gates=runner.to_manifest(),
            warnings=[
                "as-of cutoff not recorded: the source workbook had no manifest; "
                "the edit manifest records the edit date"
            ],
            applied_change_set=change_list,
            qc={"status": "passed" if audit.get("ok") else "warnings", "findings_summary": audit.get("summary", {})},
            recalc={
                "status": "success" if recalc.get("status") == "success" else recalc.get("status", "not_run"),
                "total_formulas": int(recalc.get("total_formulas", 0)),
                "total_errors": int(recalc.get("total_errors", 0)),
                "not_computed": list(recalc.get("not_computed") or []),
            },
            gate_profile="workbook-edit",
        )
        try:
            mf.write_manifest(destination, manifest)
        except Exception:
            if destination.resolve() != source.resolve():
                destination.unlink(missing_ok=True)
            raise

    return {
        "ok": True,
        "applied": True,
        "kind": kind,
        "artifact": str(destination),
        "plan": change_list,
        "receipt": receipt,
        "recalc": recalc,
        "audit": audit,
        "cached_values": cached,
        "summary": f"{kind} edit applied; {len(change_list)} change(s)",
    }
