"""Generate the workbook template skeletons from their YAML contracts (FR-030).

The YAML contract is authoritative for the core calculation arc; the `.xlsx`
skeleton is the analyst-facing reference file. This script makes the two agree:
every contract sheet exists, every core formula sits in its declared cell, and
the Checks sheet carries the contract checks.
"""
from __future__ import annotations

from pathlib import Path

import openpyxl
import yaml
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.worksheet import Worksheet

from .paths import kit_root
from .template_model import MODEL_TEMPLATE_DIR
from .template_registry import TemplateRegistry


def _sheet_and_cell(reference: str) -> tuple[str, str]:
    sheet, _, address = str(reference).partition("!")
    return sheet.strip("'"), address.replace("$", "")


def _cover(sheet: Worksheet, contract: dict) -> None:
    sheet["A1"] = contract["id"]
    sheet["B1"] = str(contract.get("version", ""))
    sheet["A2"] = "Workbook template skeleton (073)"
    sheet["A3"] = "Construction notes"
    sheet["A4"] = f"{contract.get('kind', 'xlsx')} template: {', '.join(contract.get('sheets') or [])}"
    sheet["A5"] = f"Wiring rationale: {contract.get('wiring_rationale', '')}"
    for row in range(1, 6):
        sheet.cell(row=row, column=1).font = openpyxl.styles.Font(bold=row == 1)


def _inputs(sheet: Worksheet) -> None:
    for column, header in enumerate(("Input", "Value", "Source", "Origin"), start=1):
        cell = sheet.cell(row=1, column=column, value=header)
        cell.font = openpyxl.styles.Font(bold=True)


def _calculation(sheet: Worksheet) -> None:
    cell = sheet.cell(row=1, column=1, value="Line item")
    cell.font = openpyxl.styles.Font(bold=True)


def _checks(sheet: Worksheet, contract: dict) -> None:
    headers = ("Check id", "Label", "Formula", "Category", "Status", "Severity")
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=column, value=header)
        cell.font = openpyxl.styles.Font(bold=True)
    for index, check in enumerate(contract.get("core_checks") or [], start=2):
        sheet.cell(row=index, column=1, value=check.get("id"))
        sheet.cell(row=index, column=2, value=check.get("label"))
        sheet.cell(row=index, column=3, value=check.get("formula"))
        sheet.cell(row=index, column=4, value="core")
        sheet.cell(row=index, column=5, value=f'=IF(C{index},"PASS","FAIL")')
        sheet.cell(row=index, column=6, value=check.get("severity", "critical"))


def build_template(contract: dict, destination: Path) -> Path:
    workbook = openpyxl.Workbook()
    workbook.properties.title = str(contract["id"])
    workbook.properties.description = str(contract.get("wiring_rationale", ""))
    default = workbook.active
    workbook.remove(default)
    sheets: dict[str, Worksheet] = {}
    for name in contract.get("sheets") or ["Cover", "Inputs", "Checks"]:
        sheets[name] = workbook.create_sheet(str(name))

    if "Cover" in sheets:
        _cover(sheets["Cover"], contract)
    if "Inputs" in sheets:
        _inputs(sheets["Inputs"])
    for name, sheet in sheets.items():
        if name not in {"Cover", "Inputs", "Checks", "Sources", "Audit"}:
            _calculation(sheet)
    if "Checks" in sheets:
        _checks(sheets["Checks"], contract)
    if "Sources" in sheets:
        sheets["Sources"]["A1"] = "Source id"
    if "Audit" in sheets:
        sheets["Audit"]["A1"] = "Audit rule"

    for item in contract.get("core_formula_cells") or []:
        sheet_name, address = _sheet_and_cell(item["cell_ref"])
        if sheet_name in sheets:
            sheets[sheet_name][address] = item["formula"]
    for item in contract.get("core_values") or []:
        sheet_name, address = _sheet_and_cell(item["cell_ref"])
        if sheet_name in sheets:
            sheets[sheet_name][address] = item["value"]

    workbook.defined_names.add(DefinedName("ModelVersion", attr_text="Cover!$B$1"))
    for name, reference in (contract.get("core_named_ranges") or {}).items():
        workbook.defined_names.add(DefinedName(str(name), attr_text=str(reference)))

    charts = contract.get("core_charts") or []
    if charts:
        from . import xlsx_charts

        chart_sheets = [
            {"name": name, "role": "chart" if name == "Waterfall" else "data"}
            for name in sheets
        ]
        xlsx_charts.add_charts(workbook, {"charts": charts, "sheets": chart_sheets})

    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(destination)
    workbook.close()
    return destination


def build_model_templates(out_dir: str | Path | None = None) -> list[Path]:
    root = kit_root()
    model_dir = root / MODEL_TEMPLATE_DIR
    registry = TemplateRegistry.load()
    written = []
    for contract_path in sorted(model_dir.glob("*.yaml")):
        contract = yaml.safe_load(contract_path.read_text(encoding="utf-8")) or {}
        if not contract.get("id") or not contract.get("version"):
            continue
        entry = registry.resolve(str(contract["id"]), str(contract["version"]))
        destination = Path(out_dir) / Path(entry.path).name if out_dir else root / entry.path
        written.append(build_template(contract, destination))
    return written


if __name__ == "__main__":
    for output in build_model_templates():
        print(output)
