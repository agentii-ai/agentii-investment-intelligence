"""Cached model values for the model→deck handoff (FR-042, FR-090).

The delivered workbook is the openpyxl package with LibreOffice-computed cached values
injected at the XML level (FR-029), so `data_only=True` normally returns the value. The
kernel still writes a bounded values sidecar beside the workbook; readers fall back to
it only when `data_only` returns None (for example, a formula the engine could not
evaluate).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping

import openpyxl

from . import manifest as mf
from .paths import GateError, UsageError

VALUES_SUFFIX = ".values.json"
MAX_CELLS = 200_000


def values_path(model_path: str | Path) -> Path:
    model = Path(model_path)
    return model.with_name(model.name + VALUES_SUFFIX)


def write_values(model_path: str | Path, recalculated_path: str | Path) -> Path | None:
    """Write `Sheet!A1 -> value` for every non-empty cell of the recalculated copy."""
    model = Path(model_path)
    recalculated = Path(recalculated_path)
    if not model.is_file() or not recalculated.is_file():
        return None
    workbook = openpyxl.load_workbook(recalculated, data_only=True)
    values: dict[str, object] = {}
    truncated = False
    for worksheet in workbook.worksheets:
        for row in worksheet.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                if len(values) >= MAX_CELLS:
                    truncated = True
                    break
                if isinstance(cell.value, (int, float, bool, str)):
                    values[f"{worksheet.title}!{cell.coordinate}"] = cell.value
            if truncated:
                break
        if truncated:
            break
    workbook.close()
    payload = {
        "model": model.name,
        "model_hash": mf.sha256_file(model),
        "truncated": truncated,
        "values": values,
    }
    path = values_path(model)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def load_values(model_path: str | Path) -> dict:
    path = values_path(model_path)
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if payload.get("model_hash") != mf.sha256_file(model_path):
        return {}
    return payload.get("values") or {}


def cell_value(model_path: str | Path, sheet: str, address: str, *, cached: object = None) -> object:
    """Return the cached workbook value, else the recalculated sidecar value."""
    if cached is not None:
        return cached
    return load_values(model_path).get(f"{sheet}!{address.replace('$', '')}")


def value_from_workbook(model_path: str | Path, sheet: str, address: str) -> object:
    path = Path(model_path)
    if not path.is_file():
        raise UsageError(f"model not found: {path}")
    workbook = openpyxl.load_workbook(path, data_only=True)
    value = None
    if sheet in workbook.sheetnames:
        value = workbook[sheet][address.replace("$", "")].value
    workbook.close()
    if value is not None:
        return value
    return load_values(path).get(f"{sheet}!{address.replace('$', '')}")


def require_values(model_path: str | Path) -> dict:
    values = load_values(model_path)
    if not values:
        raise GateError(
            f"model has no cached values; rebuild it with the Office kernel or pass a workbook with values ({Path(model_path).name})"
        )
    return values


def sidecar_map(model_path: str | Path) -> Mapping[str, object]:
    return load_values(model_path)
