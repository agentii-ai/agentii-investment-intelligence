"""Deck refresh and model sync with an explicit change list (FR-085–FR-092)."""
from __future__ import annotations

import json
import re
import shutil
import uuid
from datetime import date
from pathlib import Path
from typing import Mapping, Sequence

import openpyxl
from pptx import Presentation
from pptx.chart.data import CategoryChartData

from . import manifest as mf, model_values, pptx_check, pptx_tokens, pptx_objects
from .render import persist_render, render_artifact
from .office_gates import GateResult, GateRunner
from .paths import GateError, StaleError, UsageError, kit_root, quarantine_dir
from .pptx_check import NUMBER, SCALES

BINDINGS_SUFFIX = ".bindings.json"

QC_BLOCKING = tuple(gate for gate in pptx_check.BLOCKING_GATES if gate != "manifest")


def _enforce_qc(qc: Mapping, *, strict_argument: bool = True) -> None:
    """A refresh/sync must not deliver a deck whose blocking QC gates failed.

    A deck without a source spec has no argument baseline to compare against;
    the caller may keep the pre-existing argument finding advisory. A deck with
    a spec must pass the argument/pitch gates like a build.
    """
    gates = qc.get("gates") or {}
    blocking = [gate for gate in QC_BLOCKING if gate != "deck-argument" or strict_argument]
    failed = [gate for gate in blocking if gates.get(gate) == "fail"]
    if failed:
        details = "; ".join(qc.get("issues") or []) or ", ".join(failed)
        raise GateError(f"deck QC failed: {details}")


def bindings_path(deck_path: str | Path) -> Path:
    deck = Path(deck_path)
    return deck.with_name(deck.name + BINDINGS_SUFFIX)


def write_bindings(deck_path: str | Path, spec: Mapping, model_path: str | Path | None) -> Path:
    values_file = model_values.values_path(model_path) if model_path else None
    charts = {chart["id"]: chart for chart in spec.get("charts") or []}
    payload = {
        "deck": Path(deck_path).name,
        "model": Path(model_path).name if model_path else None,
        "model_hash": mf.sha256_file(model_path) if model_path else None,
        "values_hash": mf.sha256_file(values_file) if values_file and values_file.is_file() else None,
        "bindings": [
            {
                "id": binding["id"],
                "slide_index": binding["slide_index"],
                "object_id": binding["object_id"],
                "target": binding["target"],
                "expected_value": binding.get("expected_value"),
                "format": binding.get("format"),
                "chart": {
                    key: charts[binding["object_id"]].get(key)
                    for key in ("chart_type", "title", "data_ref", "series")
                }
                if binding.get("object_id") in charts
                else None,
            }
            for binding in spec.get("bindings") or []
        ],
    }
    path = bindings_path(deck_path)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def load_bindings(deck_path: str | Path) -> dict:
    path = bindings_path(deck_path)
    if not path.is_file():
        raise GateError(f"deck has no bindings sidecar: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Number rewriting


def _scale(suffix: str | None) -> float:
    return SCALES.get(suffix, 1) if suffix else 1


def _value_of(match: re.Match) -> float:
    return float(match.group("number").replace(",", "")) * _scale(match.group("suffix"))


def _format_like(match: re.Match, new_value: float, standard: Mapping | None = None) -> str:
    raw = match.group(0)
    if standard:
        suffix = standard.get("suffix", "M")
        factor = _scale(suffix)
        decimals = int(standard.get("decimals", 0))
        scaled = new_value / factor
        text = f"{scaled:,.{decimals}f}"
        currency = match.group("currency") or standard.get("currency", "")
        return f"{currency}{text}{suffix}"
    suffix = match.group("suffix") or ""
    factor = _scale(suffix)
    scaled = new_value / factor
    decimals = len(match.group("number").split(".")[1]) if "." in match.group("number") else 0
    use_commas = "," in match.group("number")
    if use_commas:
        text = f"{scaled:,.{decimals}f}"
    else:
        text = f"{scaled:.{decimals}f}"
    if suffix:
        separator = " " if raw[match.end("number") - match.start() :].startswith(" ") else ""
        return f"{match.group('currency') or ''}{text}{separator}{suffix}"
    return f"{match.group('currency') or ''}{text}"


def _replace_in_text(text: str, changes: Sequence[Mapping], standard: Mapping | None = None) -> tuple[str, list[tuple[str, str]]]:
    applied: list[tuple[str, str]] = []

    def substitute(match: re.Match) -> str:
        value = _value_of(match)
        for change in changes:
            if abs(value - float(change["find"])) <= max(1e-6, abs(float(change["find"])) * 1e-9):
                replacement = _format_like(match, float(change["replace"]), standard)
                raw = match.group(0)
                leading = raw[: len(raw) - len(raw.lstrip())]
                trailing = raw[len(raw.rstrip()) :]
                final = f"{leading}{replacement}{trailing}"
                applied.append((raw, final))
                return final
        return match.group(0)

    return NUMBER.sub(substitute, text), applied


def _iter_runs(slide):
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    yield "shape", shape.name, run
        if getattr(shape, "has_table", False) and shape.has_table:
            for row_index, row in enumerate(shape.table.rows):
                for col_index, cell in enumerate(row.cells):
                    for paragraph in cell.text_frame.paragraphs:
                        for run in paragraph.runs:
                            yield "table", f"{shape.name}[{row_index},{col_index}]", run


def _axis_runs(shape):
    try:
        axes = (shape.chart.category_axis, shape.chart.value_axis)
    except (AttributeError, ValueError):
        return
    for axis in axes:
        if axis is None:
            continue
        try:
            if not axis.has_title:
                continue
            text_frame = axis.axis_title.text_frame
        except (AttributeError, ValueError):
            continue
        for paragraph in text_frame.paragraphs:
            for run in paragraph.runs:
                yield "chart-axis", f"{shape.name} axis title", run


def plan_refresh(deck_path: str | Path, mapping: Mapping) -> list[dict]:
    presentation = Presentation(str(deck_path))
    changes = list(mapping.get("changes") or [])
    changes += [
        {"find": item["find"], "replace": item["replace"]}
        for item in mapping.get("derived") or []
        if item.get("action", "recalculate") == "recalculate" and "find" in item and "replace" in item
    ]
    standard = mapping.get("standard")
    if not changes:
        raise UsageError("mapping declares no changes")
    plan: list[dict] = []
    for index, slide in enumerate(presentation.slides, start=1):
        for kind, location, run in _iter_runs(slide):
            _, applied = _replace_in_text(run.text, changes, standard)
            for old, new in applied:
                plan.append({"slide_index": index, "kind": kind, "location": location, "old": old, "new": new})
        if slide.has_notes_slide:
            text = slide.notes_slide.notes_text_frame.text
            _, applied = _replace_in_text(text, changes, standard)
            for old, new in applied:
                plan.append({"slide_index": index, "kind": "notes", "location": "speaker notes", "old": old, "new": new})
        for shape in slide.shapes:
            if getattr(shape, "has_chart", False) and shape.has_chart:
                for kind, location, run in _axis_runs(shape):
                    _, applied = _replace_in_text(run.text, changes, standard)
                    for old, new in applied:
                        plan.append({"slide_index": index, "kind": kind, "location": location, "old": old, "new": new})
                for series_index, series in enumerate(shape.chart.plots[0].series):
                    for point_index, value in enumerate(series.values):
                        if value is None:
                            continue
                        for change in changes:
                            if abs(float(value) - float(change["find"])) <= max(1e-6, abs(float(change["find"])) * 1e-9):
                                plan.append(
                                    {
                                        "slide_index": index,
                                        "kind": "chart",
                                        "location": f"{shape.name} series {series_index} point {point_index}",
                                        "old": value,
                                        "new": float(change["replace"]),
                                    }
                                )
    return plan


def _apply_plan(presentation, mapping: Mapping) -> None:
    changes = list(mapping.get("changes") or [])
    standard = mapping.get("standard")
    for slide in presentation.slides:
        for _, _, run in _iter_runs(slide):
            run.text, _ = _replace_in_text(run.text, changes, standard)
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame
            for paragraph in notes.paragraphs:
                for run in paragraph.runs:
                    run.text, _ = _replace_in_text(run.text, changes, standard)
        for shape in slide.shapes:
            if getattr(shape, "has_chart", False) and shape.has_chart:
                for _, _, run in _axis_runs(shape):
                    run.text, _ = _replace_in_text(run.text, changes, standard)
                chart = shape.chart
                plot = chart.plots[0]
                data = CategoryChartData()
                categories = [str(category) for category in plot.categories]
                data.categories = categories
                for series in plot.series:
                    values = []
                    for value in series.values:
                        new_value = value
                        for change in changes:
                            if value is not None and abs(float(value) - float(change["find"])) <= max(1e-6, abs(float(change["find"])) * 1e-9):
                                new_value = float(change["replace"])
                        values.append(new_value)
                    data.add_series(series.name, values)
                chart.replace_data(data)


def refresh_deck(
    *,
    path: str | Path,
    mapping_path: str | Path,
    out_path: str | Path,
    approve: bool = False,
) -> dict:
    deck = Path(path)
    out = Path(out_path)
    if not deck.is_file():
        raise UsageError(f"deck not found: {deck}")
    mapping = json.loads(Path(mapping_path).read_text(encoding="utf-8"))
    plan = plan_refresh(deck, mapping)
    derived = mapping.get("derived") or []
    leave_issues = [
        f"number-consistency: derived metric '{item.get('figure')}' was left stale by choice"
        for item in derived
        if item.get("action", "recalculate") == "leave"
    ]
    leave_issues += [
        f"number-consistency: derived metric '{item.get('figure')}' was not recalculated (no replacement supplied)"
        for item in derived
        if item.get("action", "recalculate") == "recalculate" and not ("find" in item and "replace" in item)
    ]
    if not plan:
        return {"ok": True, "applied": False, "plan": [], "summary": "no occurrence found; nothing to change", "derived_issues": leave_issues}
    if not approve:
        return {
            "ok": True,
            "applied": False,
            "plan": plan,
            "summary": f"{len(plan)} occurrence(s) planned; re-run with --approve to apply",
            "derived_issues": leave_issues,
        }
    if out.exists():
        raise UsageError(f"refusing to overwrite an existing artifact: {out.name}")

    run_dir = quarantine_dir() / f"refresh-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    target = run_dir / out.name
    shutil.copyfile(deck, target)
    source_sidecar = deck.with_name(deck.name + ".sources.json")
    if source_sidecar.is_file():
        shutil.copyfile(source_sidecar, target.with_name(target.name + ".sources.json"))
    presentation = Presentation(str(target))
    _apply_plan(presentation, mapping)
    presentation.save(target)

    render_dir = run_dir / "render"
    render_result = render_artifact(target, format="png", out_dir=render_dir)
    qc = pptx_check.check_deck(target, render_dir=render_dir, tokens=pptx_check.tokens_for_deck(deck))
    strict_argument = source_sidecar.is_file()
    try:
        _enforce_qc(qc, strict_argument=strict_argument)
    except GateError:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise
    runner = GateRunner(("number-consistency", "traceability", "design-conformance", "visual-render", "manifest"))
    runner.run_sequence(
        {
            "number-consistency": lambda: GateResult(
                "number-consistency",
                "fail" if qc["numbers"] else ("warn" if leave_issues else "pass"),
                qc["numbers"] + leave_issues,
                {},
            ),
            "traceability": lambda: GateResult("traceability", (qc.get("gates") or {}).get("traceability", "fail"), [], {}),
            "design-conformance": lambda: GateResult("design-conformance", "pass" if not qc["design"] else "fail", qc["design"], {}),
            "visual-render": lambda: GateResult(
                "visual-render",
                "pass" if render_result.get("status") == "rendered" else "fail",
                [] if render_result.get("ok") else [render_result.get("reason", "render failed")],
                {},
            ),
            "manifest": lambda: GateResult("manifest", "pass", [], {}),
        }
    )
    runner.require_pass()

    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(target), str(out))
    if render_result.get("ok"):
        render_result = persist_render(run_dir / "render", out, render_result)
    shutil.rmtree(run_dir, ignore_errors=True)
    _refresh_bindings(deck, out, mapping)

    manifest = None
    try:
        manifest = mf.load_manifest(deck)
    except GateError:
        manifest = None
    if manifest is None:
        manifest = _manifest_from_check(out, deck, qc, render_result)
    if manifest is not None:
        manifest["artifact"]["path"] = out.name
        manifest["deck_hash"] = mf.sha256_file(out)
        manifest["generated_at"] = mf.utc_now()
        manifest["applied_change_set"] = plan
        manifest["qc"] = {"status": "passed" if qc["ok"] else "warnings", "findings_summary": {"critical": len(qc["issues"]), "important": len(qc["numbers"]), "minor": 0}}
        manifest["render"] = {
            "status": "rendered" if render_result.get("ok") else "failed",
            "pdf": render_result.get("pdf"),
            "pngs": render_result.get("pngs") or [],
        }
        for gate_id, status in (qc.get("gates") or {}).items():
            if gate_id == "deck-argument" and status == "fail" and not strict_argument:
                status = "warn"
            mf.record_gate(manifest, gate_id, status)
        if leave_issues and not qc["numbers"]:
            mf.record_gate(manifest, "number-consistency", "warn", leave_issues)
        mf.record_gate(manifest, "manifest", "pass")
        try:
            mf.write_manifest(out, manifest)
        except Exception:
            out.unlink(missing_ok=True)
            raise
    return {
        "ok": True,
        "applied": True,
        "artifact": str(out),
        "plan": plan,
        "qc": qc,
        "derived_issues": leave_issues,
        "summary": f"{len(plan)} occurrence(s) updated atomically",
    }


# --------------------------------------------------------------------------
# Model sync


def _values_equal(old: object, new: object) -> bool:
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        return abs(float(old) - float(new)) <= max(1e-9, abs(float(old)) * 1e-9)
    return str(old) == str(new)


def _read_model_value(workbook, cached: Mapping, target: Mapping) -> object:
    sheet = target.get("sheet")
    ref = (target.get("ref") or "").replace("$", "")
    if target.get("kind") == "named_range":
        name = target.get("name")
        defined = workbook.defined_names.get(name) if name else None
        attr = str(getattr(defined, "attr_text", "") or "") if defined else ""
        if "!" not in attr:
            return None
        sheet, ref = attr.rsplit("!", 1)
        sheet = sheet.strip("'")
        ref = ref.replace("$", "")
    if not sheet or not ref or sheet not in workbook.sheetnames:
        return None
    if ":" in ref:
        from openpyxl.utils import range_boundaries

        min_col, min_row, _, _ = range_boundaries(ref)
        value = workbook[sheet].cell(row=min_row, column=min_col).value
    else:
        value = workbook[sheet][ref].value
    if value is not None:
        return value
    return cached.get(f"{sheet}!{ref}")


def plan_sync(deck_path: str | Path, model_path: str | Path) -> dict:
    payload = load_bindings(deck_path)
    if not payload.get("model"):
        raise GateError("deck has no model binding")
    # A changed sidecar is expected when the model was rebuilt or edited, so it
    # must not block sync. It is only suspicious when the model bytes are
    # unchanged and the recorded sidecar hash no longer matches — that is
    # tampering, not a model update.
    current_hash = mf.sha256_file(model_path)
    recorded_values_hash = payload.get("values_hash")
    values_file = model_values.values_path(model_path)
    if (
        payload.get("model_hash") == current_hash
        and recorded_values_hash
        and values_file.is_file()
        and mf.sha256_file(values_file) != recorded_values_hash
    ):
        raise StaleError("model values sidecar changed but the model did not; re-index the model")
    stale = payload.get("model_hash") != current_hash
    plan = []
    cached = model_values.load_values(model_path)
    workbook = openpyxl.load_workbook(model_path, data_only=True)
    try:
        for binding in payload["bindings"]:
            target = binding["target"]
            if target.get("kind") not in {"cell", "named_range"}:
                continue
            new_value = _read_model_value(workbook, cached, target)
            old_value = binding.get("expected_value")
            if new_value is None:
                continue
            if old_value is None or not _values_equal(old_value, new_value):
                plan.append(
                    {
                        "slide_index": binding["slide_index"],
                        "binding": binding["id"],
                        "object_id": binding["object_id"],
                        "old": old_value,
                        "new": new_value,
                    }
                )
    finally:
        workbook.close()
    return {"stale": stale, "plan": plan, "model_hash": current_hash, "bound_payload": payload}


def sync_deck(*, deck: str | Path, model: str | Path, approve: bool = False, out_path: str | Path | None = None) -> dict:
    deck = Path(deck)
    model = Path(model)
    if not deck.is_file() or not model.is_file():
        raise UsageError("deck or model not found")
    result = plan_sync(deck, model)
    plan = result["plan"]
    if not result["stale"] and not plan:
        return {"ok": True, "applied": False, "stale": False, "plan": [], "summary": "deck is current with the model"}
    if not approve:
        return {
            "ok": True,
            "applied": False,
            "stale": result["stale"],
            "plan": plan,
            "summary": f"{len(plan)} affected figure(s); re-run with --approve to sync",
        }
    if out_path is None:
        out_path = deck.with_name(deck.stem + "-synced" + deck.suffix)
    out = Path(out_path)
    if out.exists():
        raise UsageError(f"refusing to overwrite an existing artifact: {out.name}")
    changes = []
    for item in plan:
        old = item["old"]
        new = item["new"]
        if isinstance(old, (int, float)) and isinstance(new, (int, float)):
            changes.append({"find": float(old), "replace": float(new)})
        elif old is not None and new is not None:
            changes.append({"find": str(old), "replace": str(new)})
    run_dir = quarantine_dir() / f"sync-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    target = run_dir / out.name
    shutil.copyfile(deck, target)
    source_sidecar = deck.with_name(deck.name + ".sources.json")
    if source_sidecar.is_file():
        shutil.copyfile(source_sidecar, target.with_name(target.name + ".sources.json"))
    presentation = Presentation(str(target))
    bound_payload = result["bound_payload"]
    for item in plan:
        binding = next(
            (candidate for candidate in bound_payload["bindings"] if candidate["id"] == item["binding"]),
            None,
        )
        chart_definition = (binding or {}).get("chart")
        if not chart_definition or not chart_definition.get("series"):
            continue
        frame = next(
            (
                shape
                for slide in presentation.slides
                for shape in slide.shapes
                if shape.name == binding["object_id"] and getattr(shape, "has_chart", False)
            ),
            None,
        )
        if frame is not None:
            frame.chart.replace_data(pptx_objects.read_chart_data(chart_definition, model))
    numeric_changes = [change for change in changes if isinstance(change["find"], float)]
    text_changes = [change for change in changes if isinstance(change["find"], str)]
    for slide in presentation.slides:
        for _, _, run in _iter_runs(slide):
            if numeric_changes:
                run.text, _ = _replace_in_text(run.text, numeric_changes)
            for change in text_changes:
                run.text = run.text.replace(change["find"], change["replace"])
    presentation.save(target)
    render_result = render_artifact(target, format="png", out_dir=run_dir / "render")
    qc = pptx_check.check_deck(target, render_result=render_result, tokens=pptx_check.tokens_for_deck(deck), model=model)
    strict_argument = deck.with_name(deck.name + ".sources.json").is_file()
    try:
        _enforce_qc(qc, strict_argument=strict_argument)
    except GateError:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise

    shutil.move(str(target), str(out))
    if render_result.get("ok"):
        render_result = persist_render(run_dir / "render", out, render_result)
    shutil.rmtree(run_dir, ignore_errors=True)
    payload = result["bound_payload"]
    payload["model_hash"] = result["model_hash"]
    for binding in payload["bindings"]:
        match = next((item for item in plan if item["binding"] == binding["id"]), None)
        if match:
            binding["expected_value"] = match["new"]
    bindings_path(out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    try:
        manifest = mf.load_manifest(deck)
    except GateError:
        manifest = _manifest_from_check(out, deck, qc, render_result)
    if manifest is not None:
        manifest["artifact"]["path"] = out.name
        manifest["deck_hash"] = mf.sha256_file(out)
        manifest["model_hash"] = result["model_hash"]
        manifest["applied_change_set"] = plan
        manifest["generated_at"] = mf.utc_now()
        manifest["render"] = {
            "status": "rendered" if render_result.get("ok") else "failed",
            "pdf": render_result.get("pdf"),
            "pngs": render_result.get("pngs") or [],
        }
        for gate_id, status in (qc.get("gates") or {}).items():
            if gate_id == "deck-argument" and status == "fail" and not strict_argument:
                status = "warn"
            mf.record_gate(manifest, gate_id, status)
        mf.record_gate(manifest, "manifest", "pass")
        try:
            mf.write_manifest(out, manifest)
        except Exception:
            out.unlink(missing_ok=True)
            raise
    return {
        "ok": True,
        "applied": True,
        "stale": False,
        "artifact": str(out),
        "plan": plan,
        "summary": f"{len(plan)} affected figure(s) synced; model hash {result['model_hash'][:19]}…",
    }


def _deck_spec_source(deck: Path) -> tuple[dict | None, Path | None]:
    """Read the sidecar deck spec without requiring a manifest."""
    try:
        sources = mf.read_sources(deck)
        spec_path = Path(str(sources.get("spec") or ""))
        if spec_path.is_file():
            return json.loads(spec_path.read_text(encoding="utf-8")), spec_path
    except (OSError, json.JSONDecodeError, TypeError):
        pass
    return None, None


def _manifest_from_check(out_deck: Path, source_deck: Path, qc: Mapping, render_result: Mapping) -> dict:
    """A manifest for an edited deck whose source had none (contract: every edit writes one).

    The manifest must describe the deck it actually edits: deck type and spec
    version come from the source deck spec when available, and ``template`` and
    ``office-compat`` are evaluated rather than defaulted. A missing spec is
    recorded honestly as unknown, not guessed as a pitch deck.
    """
    from . import office_gates as og
    from .template_registry import TemplateRegistry

    spec, spec_path = _deck_spec_source(source_deck)
    deck_type = str((spec or {}).get("deck_type") or "unknown")
    spec_version = str((spec or {}).get("spec_version") or "2.0")
    if spec_version not in {"2.0", "2.1", "2.2"}:
        spec_version = "2.0"
    token_file = pptx_tokens.token_path("default")
    template_id = str(((spec or {}).get("template") or {}).get("id") or "house-research-deck")
    try:
        entry = TemplateRegistry.load().resolve(template_id)
        template_file = kit_root() / entry.path
        template_gate = og.gate_template(entry.to_dict(), None)
        template = {
            "id": entry.id,
            "version": entry.version,
            "source_hash": mf.sha256_file(template_file),
        }
    except Exception:
        template_file = kit_root() / "templates" / "office" / "decks" / "house-research-deck.pptx"
        template_gate = GateResult(
            "template", "warn", ["template: house template not registered"], {}
        )
        template = {
            "id": "house-research-deck",
            "version": "1.0.0",
            "source_hash": mf.sha256_file(template_file)
            if template_file.is_file()
            else mf.sha256_file(source_deck),
        }

    gate_status = dict(qc.get("gates") or {})
    required = dict(gate_status)
    required.pop("manifest", None)
    if spec is None and required.get("deck-argument") == "fail":
        required["deck-argument"] = "warn"
    required["template"] = template_gate.status
    required["office-compat"] = og.gate_office_compat(out_deck, "pptx").status
    if spec and deck_type == "pitch-deck" and spec_version in {"2.1", "2.2"}:
        required.setdefault("pitch-skeleton", og.gate_pitch_skeleton(spec).status)
        required.setdefault("pitch-argument", og.gate_pitch_argument(spec).status)
        required.setdefault("pitch-rubric", og.gate_pitch_rubric(spec).status)
    required["manifest"] = "pass"
    gates = [mf.make_gate(gate, status) for gate, status in required.items()]
    warnings = []
    if spec is None:
        warnings.append(
            "deck spec not found: refresh manifest records deck_type=unknown and spec_version=2.0"
        )
    manifest = mf.new_manifest(
        artifact_path=out_deck,
        artifact_type="pptx",
        spec_version=spec_version,
        spec_hash=mf.sha256_file(spec_path) if spec_path else mf.sha256_file(source_deck),
        deck_type=deck_type,
        template=template,
        tokens={"version": pptx_tokens.load_tokens()["version"], "hash": mf.sha256_file(token_file)},
        profile={"id": "deck-refresh", "version": "1.0.0"},
        source_hashes=[mf.sha256_file(source_deck)],
        as_of_date=date.today().isoformat(),
        deck_hash=mf.sha256_file(out_deck),
        gates=gates,
        warnings=warnings,
        render={
            "status": "rendered" if render_result.get("ok") else "failed",
            "pdf": render_result.get("pdf"),
            "pngs": render_result.get("pngs") or [],
        },
        qc={"status": "passed" if qc.get("ok") else "warnings", "findings_summary": {"critical": len(qc.get("issues") or []), "important": len(qc.get("numbers") or []), "minor": 0}},
        gate_profile="deck-refresh",
    )
    try:
        mf.write_manifest(
            out_deck,
            manifest,
            source_files={"source": source_deck, "tokens": token_file, "template": template_file},
        )
    except Exception:
        if out_deck.resolve() != source_deck.resolve():
            out_deck.unlink(missing_ok=True)
        raise
    return manifest


def _refresh_bindings(source_deck: str | Path, out_deck: str | Path, mapping: Mapping) -> None:
    try:
        payload = load_bindings(source_deck)
    except GateError:
        return
    changes = list(mapping.get("changes") or [])
    for binding in payload.get("bindings") or []:
        expected = binding.get("expected_value")
        for change in changes:
            find = change.get("find")
            if find is None:
                continue
            if isinstance(expected, (int, float)) and isinstance(find, (int, float)):
                if abs(float(expected) - float(find)) <= max(1e-6, abs(float(find)) * 1e-9):
                    binding["expected_value"] = change.get("replace")
            elif expected is not None and str(expected) == str(find):
                binding["expected_value"] = change.get("replace")
    bindings_path(out_deck).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def is_current(deck: str | Path, model: str | Path) -> bool:
    payload = load_bindings(deck)
    return payload.get("model_hash") == mf.sha256_file(model)
