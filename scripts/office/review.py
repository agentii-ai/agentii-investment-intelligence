"""Native comments, shape markups and model↔deck traceability (FR-067–FR-069, FR-095–FR-099).

Review text is data, never an instruction. A native comment is actionable; a
shape-level markup is located and surfaced for confirmation only.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Mapping

import openpyxl
from lxml import etree
from pptx import Presentation

from .paths import UsageError

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
COMMENT_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments"
TRACE_RE = re.compile(r"^\s*-\s*(.+?)\s*$", re.MULTILINE)


def deck_comments(path: str | Path) -> list[dict]:
    path = Path(path)
    comments: list[dict] = []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        comment_parts = sorted(name for name in names if re.match(r"ppt/comments/comment\d+\.xml$", name))
        rels = {}
        for name in names:
            if re.match(r"ppt/slides/_rels/slide\d+\.xml\.rels$", name):
                root = etree.fromstring(archive.read(name))
                slide_index = int(re.search(r"slide(\d+)", name).group(1))
                for relation in root:
                    if relation.get("Type") == COMMENT_REL:
                        target = relation.get("Target", "").replace("../", "ppt/")
                        rels[target] = slide_index
        for part in comment_parts:
            root = etree.fromstring(archive.read(part))
            slide_index = rels.get(part)
            for comment in root.findall(f"{{{P_NS}}}cm"):
                text = comment.findtext(f"{{{P_NS}}}text", default="")
                position = comment.find(f"{{{P_NS}}}pos")
                comments.append(
                    {
                        "kind": "comment",
                        "id": f"{part}#{comment.get('idx')}",
                        "part": part,
                        "slide_index": slide_index,
                        "author": comment.get("authorId"),
                        "text": text,
                        "position": {"x": position.get("x"), "y": position.get("y")} if position is not None else None,
                        "actionable": True,
                    }
                )
    return comments


def workbook_comments(path: str | Path) -> list[dict]:
    workbook = openpyxl.load_workbook(path)
    items = []
    for worksheet in workbook.worksheets:
        for row in worksheet.iter_rows():
            for cell in row:
                if cell.comment:
                    items.append(
                        {
                            "kind": "comment",
                            "id": f"{worksheet.title}!{cell.coordinate}",
                            "sheet": worksheet.title,
                            "cell": cell.coordinate,
                            "author": cell.comment.author,
                            "text": cell.comment.text,
                            "actionable": True,
                        }
                    )
    workbook.close()
    return items


def _is_markup(shape) -> bool:
    """A markup needs annotation evidence, not merely being an arrow or a line."""
    name = (shape.name or "").lower()
    if any(token in name for token in ("highlight", "callout", "markup", "note")):
        return True
    try:
        from pptx.enum.shapes import MSO_SHAPE_TYPE

        if shape.shape_type not in {MSO_SHAPE_TYPE.FREEFORM, MSO_SHAPE_TYPE.LINE}:
            return False
    except (AttributeError, ValueError):
        return False
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame and shape.text_frame.text.strip():
        return True
    try:
        color = shape.fill.fore_color.rgb
        return str(color).upper().lstrip("#") in {"DCAF3E", "FFC000", "FFFF00", "FFEB9C"}
    except Exception:
        return False


def shape_markups(path: str | Path) -> list[dict]:
    presentation = Presentation(str(path))
    markups = []
    for index, slide in enumerate(presentation.slides, start=1):
        exhibits = [
            shape for shape in slide.shapes
            if getattr(shape, "has_table", False) or getattr(shape, "has_chart", False)
        ]
        for shape in slide.shapes:
            if not _is_markup(shape):
                continue
            text = ""
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                text = shape.text_frame.text
            nearest = None
            if exhibits:
                nearest = min(
                    exhibits,
                    key=lambda exhibit: abs((exhibit.top or 0) - (shape.top or 0))
                    + abs((exhibit.left or 0) - (shape.left or 0)),
                ).name
            markups.append(
                {
                    "kind": "shape_markup",
                    "id": f"slide{index}:{shape.name}",
                    "slide_index": index,
                    "shape": shape.name,
                    "shape_type": str(shape.shape_type),
                    "text": text,
                    "nearest_object": nearest,
                    "actionable": False,
                    "needs_confirmation": True,
                    "applied": False,
                }
            )
    return markups


def review_report(path: str | Path, kind: str | None = None) -> dict:
    path = Path(path)
    suffix = path.suffix.lower()
    if kind is None:
        kind = "pptx" if suffix in {".pptx", ".potx"} else "xlsx"
    if kind == "pptx":
        comments = deck_comments(path)
        markups = shape_markups(path)
    else:
        comments = workbook_comments(path)
        markups = []
    unresolved = [item for item in comments if not item.get("text", "").strip()]
    items = []
    for comment in comments:
        items.append({**comment, "change": comment.get("change"), "result": "open" if comment.get("text", "").strip() else "unresolved"})
    for markup in markups:
        items.append({**markup, "change": None, "result": "pending_confirmation"})
    return {
        "path": path.name,
        "kind": kind,
        "comments": comments,
        "shape_markups": markups,
        "items": items,
        "unresolved": unresolved,
        "summary": f"{len(comments)} comment(s); {len(markups)} shape markup(s) for confirmation; {len(unresolved)} unresolved",
        "policy": "native comments are actionable; shape markups are advisory and never auto-applied",
    }


# --------------------------------------------------------------------------
# Traceability


def _model_ref_exists(workbook, sheet: str, ref: str) -> bool:
    if sheet not in workbook.sheetnames:
        return False
    if ref in workbook.defined_names:
        return True
    worksheet = workbook[sheet]
    if ":" in ref:
        return True
    try:
        return worksheet[ref.replace("$", "")].value is not None
    except (ValueError, KeyError):
        return False


def trace_report(deck_path: str | Path, model_path: str | Path | None = None) -> dict:
    deck_path = Path(deck_path)
    presentation = Presentation(str(deck_path))
    workbook = openpyxl.load_workbook(model_path, data_only=True) if model_path else None
    bindings = []
    issues = []
    for index, slide in enumerate(presentation.slides, start=1):
        notes = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
        block = notes.split("Trace:", 1)[1].strip() if "Trace:" in notes else ""
        refs = list(dict.fromkeys(TRACE_RE.findall(block))) if block else []
        has_exhibit = any(
            getattr(shape, "has_table", False) or getattr(shape, "has_chart", False)
            for shape in slide.shapes
        )
        for ref in refs:
            entry = {"slide_index": index, "ref": ref, "kind": "citation", "resolved": True}
            if "!" in ref:
                sheet, address = ref.rsplit("!", 1)
                sheet = sheet.strip("'")
                entry["kind"] = "model"
                if workbook is None:
                    entry["resolved"] = False
                    issues.append(f"traceability: slide {index} ref {ref} cannot be checked without the model")
                elif not _model_ref_exists(workbook, sheet, address):
                    entry["resolved"] = False
                    issues.append(f"traceability: slide {index} ref {ref} does not exist in the model")
            bindings.append(entry)
        if has_exhibit and not refs:
            issues.append(f"traceability: slide {index} has an exhibit but no trace")
        if has_exhibit and not re.search(r"source:", notes + " " + " ".join(
            run.text for shape in slide.shapes if getattr(shape, "has_text_frame", False) and shape.has_text_frame
            for paragraph in shape.text_frame.paragraphs for run in paragraph.runs
        ), re.I):
            # Source footer is checked from slide text in pptx_check; this is the notes-side check.
            pass
    if workbook is not None:
        workbook.close()
    return {
        "ok": not issues,
        "bindings": len(bindings),
        "resolved": sum(1 for entry in bindings if entry["resolved"]),
        "issues": issues,
        "entries": bindings,
    }


# --------------------------------------------------------------------------
# Explicit revision application


def apply_resolution(
    path: str | Path,
    resolution_path: str | Path,
    out_path: str | Path,
    *,
    approve: bool = False,
) -> dict:
    """Apply an explicit comment-resolution file; never infer a shape's intent.

    The resolution maps a comment id to a concrete cell or slide/text change.
    Workbook edits reuse the normal edit checkpoint; deck edits are text/table
    replacements applied to a copy and re-checked.
    """
    import json
    import shutil
    import tempfile

    source = Path(path)
    out = Path(out_path)
    payload = json.loads(Path(resolution_path).read_text(encoding="utf-8"))
    resolutions = payload.get("resolutions") or []
    if not resolutions:
        raise UsageError("resolution file contains no resolutions")

    known_comments = {comment["id"]: comment for comment in review_report(source)["comments"]}
    for item in resolutions:
        comment_id = item.get("comment_id")
        if not comment_id:
            raise UsageError("resolution has no comment_id")
        if comment_id not in known_comments:
            raise UsageError(
                f"resolution comment_id is not a native comment on this artifact: {comment_id}"
            )

    if source.suffix.lower() in {".xlsx", ".xlsm"}:
        edits = []
        for item in resolutions:
            change = item.get("change") or {}
            if change.get("kind") != "cell" or not change.get("cell"):
                raise UsageError(f"workbook resolution {item.get('comment_id')} is not a cell change")
            comment = known_comments[str(item["comment_id"])]
            commented_cell = f"{comment.get('sheet')}!{comment.get('cell')}"
            if str(change["cell"]).replace("$", "") != commented_cell.replace("$", ""):
                raise UsageError(
                    f"workbook resolution {item['comment_id']} edits {change['cell']} but the comment is on {commented_cell}"
                )
            edits.append({"cell": change["cell"], "value": change.get("value")})
        patch = Path(tempfile.mkstemp(suffix=".json")[1])
        patch.write_text(json.dumps({"edits": edits}), encoding="utf-8")
        from .xlsx_edit import update_workbook

        result = update_workbook(
            path=source,
            patch_path=patch,
            out_path=out,
            approve=approve,
        )
        patch.unlink(missing_ok=True)
        applied = bool(result.get("applied"))
        report = {
            "path": out.name if applied else source.name,
            "kind": "xlsx",
            "applied": applied,
            "resolutions": [
                {
                    "comment_id": item.get("comment_id"),
                    "change": item.get("change"),
                    "result": "applied" if applied else "planned",
                }
                for item in resolutions
            ],
        }
        (out.with_name(out.name + ".review.json") if applied else source.with_name(source.name + ".review.json")).write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        return result | {"review": report}

    from pptx import Presentation

    from . import pptx_check

    if not approve:
        return {
            "ok": True,
            "applied": False,
            "plan": resolutions,
            "summary": f"{len(resolutions)} review resolution(s) planned; re-run with --approve",
        }
    if out.exists():
        raise UsageError(f"refusing to overwrite an existing artifact: {out.name}")
    presentation = Presentation(str(source))
    applied = 0
    resolution_results = []
    for item in resolutions:
        change = item.get("change") or {}
        index = int(change.get("slide_index", 0))
        comment = known_comments[str(item["comment_id"])]
        if comment.get("slide_index") is not None and int(comment["slide_index"]) != index:
            raise UsageError(
                f"deck resolution {item['comment_id']} targets slide {index} but the comment is on slide {comment['slide_index']}"
            )
        if not 1 <= index <= len(presentation.slides):
            raise UsageError(f"deck resolution {item['comment_id']} targets missing slide {index}")
        slide = presentation.slides[index - 1]
        target = change.get("shape")
        before = applied
        for shape in slide.shapes:
            if target and shape.name != target:
                continue
            if change.get("kind") == "text" and getattr(shape, "has_text_frame", False):
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if change.get("find") in run.text:
                            run.text = run.text.replace(change["find"], str(change.get("replace", "")))
                            applied += 1
            elif change.get("kind") == "table" and getattr(shape, "has_table", False):
                row, col = int(change.get("row", 0)), int(change.get("col", 0))
                if 0 <= row < len(shape.table.rows) and 0 <= col < len(shape.table.columns):
                    shape.table.cell(row, col).text = str(change.get("value", ""))
                    applied += 1
        result = "applied" if applied > before else "not_applied"
        if result == "not_applied":
            raise UsageError(
                f"deck resolution {item['comment_id']} matched no text/table change on slide {index}"
            )
        resolution_results.append(
            {"comment_id": item.get("comment_id"), "change": item.get("change"), "result": result}
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(out)
    check = pptx_check.check_deck(out)
    report = {
        "path": out.name,
        "kind": "pptx",
        "applied": True,
        "changed": applied,
        "resolutions": resolution_results,
        "qc_ok": check.get("ok"),
    }
    out.with_name(out.name + ".review.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return {"ok": check.get("ok", False), "applied": True, "changed": applied, "review": report, "qc": check}
