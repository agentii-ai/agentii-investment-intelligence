"""End-to-end golden artifacts for the Office kernel.

US1: auditable workbook. Later stories extend this file with charts (US2),
edits (US3), decks (US4) and review/sync (US6).
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import openpyxl
import pytest

from office import manifest as mf, xlsx_audit, xlsx_build

pytestmark = [pytest.mark.office, pytest.mark.acceptance]

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks"
MODELS = (
    "3-statement",
    "dcf",
    "comps",
    "lbo",
    "sotp",
    "statement-export",
    "scenario-sensitivity",
)


def _build(tmp_path: Path, name: str) -> dict:
    return xlsx_build.build_workbook(
        spec_path=FIXTURES / f"{name}.json",
        out_path=tmp_path / f"{name}.xlsx",
    )


@pytest.mark.parametrize("name", MODELS)
def test_every_model_fixture_builds_and_passes_gates(tmp_path, name):
    result = _build(tmp_path, name)
    assert result["ok"] is True
    artifact = Path(result["artifact"])
    assert artifact.is_file()

    # No repair: a clean OOXML package that openpyxl can reopen.
    with zipfile.ZipFile(artifact) as archive:
        assert archive.testzip() is None
        assert "xl/workbook.xml" in archive.namelist()
    workbook = openpyxl.load_workbook(artifact)
    assert workbook.sheetnames[0] == "Cover"
    workbook.close()

    # Recalc clean and every critical check ties.
    assert result["recalc"]["total_errors"] == 0
    assert result["recalc"]["status"] == "success"
    assert all(check["passed"] for check in result["recalc"]["checks"])

    # Audit clean and manifest valid + current.
    assert result["audit"]["summary"]["critical"] == 0
    verification = mf.verify_manifest(artifact)
    assert verification["ok"] is True, verification


def test_three_statement_golden_details(tmp_path):
    result = _build(tmp_path, "3-statement")
    workbook = openpyxl.load_workbook(result["artifact"])
    model = workbook["Model"]
    assert model["B2"].value == "=Inputs!$B$2"
    assert model["B3"].value == "=Inputs!$B$2*(1+Inputs!$B$3)"
    assert model["B3"].font.color.rgb.endswith("008000")  # cross-sheet green
    inputs = workbook["Inputs"]
    assert inputs["B2"].comment and "p.42" in inputs["B2"].comment.text
    assert workbook["Checks"]["E2"].value.startswith("=IF(")
    assert workbook["Audit"]["A2"].value == "core"
    assert "Revenue_FY2025" in workbook.defined_names
    workbook.close()


def test_dcf_has_native_charts_and_dashboard_figures(tmp_path):
    result = _build(tmp_path, "dcf")
    assert result["ok"] is True
    with zipfile.ZipFile(result["artifact"]) as archive:
        charts = [name for name in archive.namelist() if name.startswith("xl/charts/chart") and name.endswith(".xml")]
        assert len(charts) >= 6
        chart_xml = archive.read(sorted(charts)[0]).decode("utf-8")
        assert "<numRef>" in chart_xml  # native, range-bound series
    workbook = openpyxl.load_workbook(result["artifact"])
    dashboard = workbook["Dashboard"]
    kpi_cells = [dashboard["B3"], dashboard["B4"], dashboard["B5"]]
    assert all(cell.font.size == 20 for cell in kpi_cells)
    assert all(str(cell.value).startswith("=") for cell in kpi_cells)
    assert all(cell.number_format == "#,##0.0" for cell in kpi_cells)
    workbook.close()


def test_edit_preserves_features_and_records_receipt(tmp_path):
    from office import xlsx_edit

    result = _build(tmp_path, "dcf")
    source = Path(result["artifact"])
    patch_path = tmp_path / "patch.json"
    patch_path.write_text(json.dumps({"edits": [{"cell": "Inputs!B2", "value": 125.0}]}), encoding="utf-8")
    out = tmp_path / "dcf-edited.xlsx"
    edited = xlsx_edit.update_workbook(path=source, patch_path=patch_path, out_path=out)
    assert edited["applied"] is True
    with zipfile.ZipFile(out) as archive:
        charts = [name for name in archive.namelist() if name.startswith("xl/charts/chart") and name.endswith(".xml")]
        assert len(charts) == 6
    workbook = openpyxl.load_workbook(out)
    assert "FCF_FY2026E" in workbook.defined_names
    assert workbook["Inputs"]["B2"].value == 125.0
    workbook.close()
    assert edited["receipt"]["reopen_ok"] is True
    assert "charts" in edited["receipt"]["preserved"]
    assert edited["recalc"]["total_errors"] == 0
    assert mf.verify_manifest(out)["ok"] is True

    record = {
        "gate": "X-edit",
        "applied": edited["applied"],
        "kind": edited["kind"],
        "charts_preserved": len(charts),
        "receipt": {
            "preserved": edited["receipt"]["preserved"],
            "dropped": edited["receipt"]["dropped"],
            "reopen_ok": edited["receipt"]["reopen_ok"],
        },
        "recalc_errors": edited["recalc"]["total_errors"],
        "manifest_ok": mf.verify_manifest(out)["ok"],
    }
    record_path = Path(__file__).resolve().parent / "fixtures" / "office" / "gates" / "gate-x-edit.json"
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def test_twelve_slide_deck_golden(tmp_path):
    from office import pptx_build, pptx_check

    plans = Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans"
    model = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"
    result = pptx_build.build_deck(
        spec_path=plans / "pitch-12.json",
        out_path=tmp_path / "pitch.pptx",
        model_path=model,
    )
    assert result["ok"] is True
    deck = Path(result["artifact"])
    with zipfile.ZipFile(deck) as archive:
        assert archive.testzip() is None
        assert "ppt/presentation.xml" in archive.namelist()
    presentation = pptx_check.slide_texts(__import__("pptx").Presentation(deck))
    assert len(presentation) == 12
    content = [slide for slide in presentation if slide["tables"] or slide["charts"]]
    assert len(content) == 5
    for slide in content:
        assert slide["footer"].startswith("Source:")
        assert "Trace:" in slide["notes"]
        assert slide["title"]
    assert "important information" in presentation[-1]["title"].lower()
    structure = pptx_check.structural_report(deck)
    assert structure["ok"] is True
    assert mf.verify_manifest(deck, model_path=model)["ok"] is True

    record = {
        "gate": "D",
        "slides": len(presentation),
        "content_slides": len(content),
        "tables": structure["tables"],
        "charts": structure["charts"],
        "notes": structure["notes"],
        "gates": result["gates"],
        "design_conformance": result["gates"].get("design-conformance"),
        "manifest_ok": mf.verify_manifest(deck, model_path=model)["ok"],
    }
    out = Path(__file__).resolve().parent / "fixtures" / "office" / "gates" / "gate-d-deck.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def test_pitch_grammar_gate_s_evidence(tmp_path):
    from office import pitch_argument, pptx_build

    plans = Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans"
    model = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"
    spec_path = plans / "pitch-10min.json"
    result = pptx_build.build_deck(
        spec_path=spec_path,
        out_path=tmp_path / "pitch10.pptx",
        model_path=model,
    )
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    skeleton = pitch_argument.pitch_skeleton_report(spec)
    rubric = pitch_argument.pitch_rubric_report(spec)
    gates = result["gates"]
    record = {
        "gate": "S",
        "fixture": "pitch-10min.json",
        "slides": result["slides"],
        "counted_slides": skeleton.evidence.get("counted_slides"),
        "pillars": skeleton.evidence.get("pillars"),
        "catalysts": skeleton.evidence.get("catalysts"),
        "pitch_rubric": rubric,
        "gates": gates,
        "manifest_ok": mf.verify_manifest(Path(result["artifact"]), model_path=model)["ok"],
    }
    out = Path(__file__).resolve().parent / "fixtures" / "office" / "gates" / "gate-s-pitch.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    assert gates.get("pitch-skeleton") == "pass"
    assert gates.get("pitch-argument") == "pass"
    assert record["manifest_ok"] is True


def test_review_comments_markups_and_sync(tmp_path):
    import openpyxl
    import shutil
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches

    from office import pptx_build, pptx_refresh, review

    plans = Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans"
    model = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"
    model_copy = tmp_path / "deck-model.xlsx"
    shutil.copyfile(model, model_copy)
    plan = json.loads((plans / "pitch-12.json").read_text(encoding="utf-8"))
    for slide in plan["slides"]:
        if slide["slide_index"] == 4:
            slide["title"] = "Revenue compounds 8% through FY2026E"
    plan_path = tmp_path / "pitch-neutral-title.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    deck = pptx_build.build_deck(
        spec_path=plan_path, out_path=tmp_path / "deck.pptx", model_path=model_copy
    )
    deck_path = Path(deck["artifact"])
    commented = tmp_path / "commented.pptx"

    comment_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:cmLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cm authorId="1" idx="1" dt="2026-11-23T00:00:00Z"><p:pos x="100" y="200"/>'
        "<p:text>Please tie this figure to the 10-K.</p:text></p:cm></p:cmLst>"
    )
    with zipfile.ZipFile(deck_path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    members["ppt/comments/comment1.xml"] = comment_xml.encode("utf-8")
    members["[Content_Types].xml"] = members["[Content_Types].xml"].replace(
        b"</Types>",
        b'<Override PartName="/ppt/comments/comment1.xml" '
        b'ContentType="application/vnd.openxmlformats-officedocument.presentationml.comments+xml"/></Types>',
    )
    rels_name = "ppt/slides/_rels/slide1.xml.rels"
    members[rels_name] = members[rels_name].replace(
        b"</Relationships>",
        b'<Relationship Id="rId900" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" '
        b'Target="../comments/comment1.xml"/></Relationships>',
    )
    with zipfile.ZipFile(commented, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    shutil.copyfile(pptx_refresh.bindings_path(deck_path), pptx_refresh.bindings_path(commented))
    sources = deck_path.with_name(deck_path.name + ".sources.json")
    if sources.is_file():
        shutil.copyfile(sources, commented.with_name(commented.name + ".sources.json"))

    presentation = Presentation(commented)
    shape = presentation.slides[3].shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(3), Inches(3), Inches(1.2), Inches(0.4))
    shape.name = "Highlight 1"
    presentation.save(commented)

    report = review.review_report(commented)
    assert len(report["comments"]) == 1
    assert report["shape_markups"] and report["shape_markups"][0]["actionable"] is False
    trace = review.trace_report(commented, model_copy)
    assert trace["ok"] is True, trace["issues"]

    workbook = openpyxl.load_workbook(model_copy)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model_copy)
    workbook.close()
    synced = tmp_path / "synced.pptx"
    result = pptx_refresh.sync_deck(deck=commented, model=model_copy, approve=True, out_path=synced)
    assert result["applied"] is True
    assert pptx_refresh.is_current(synced, model_copy) is True

    record = {
        "gate": "Q3",
        "comments": len(report["comments"]),
        "shape_markups": len(report["shape_markups"]),
        "markups_advisory_only": all(not markup["actionable"] for markup in report["shape_markups"]),
        "trace_bindings": trace["bindings"],
        "trace_resolved": trace["resolved"],
        "sync_applied": result["applied"],
        "sync_plan": len(result["plan"]),
        "synced_is_current": pptx_refresh.is_current(synced, model_copy),
    }
    out = Path(__file__).resolve().parent / "fixtures" / "office" / "gates" / "gate-q3-review-sync.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def test_gate_x_record(tmp_path):
    """T077: record Gate X (workbook build/audit/provenance) results."""
    records = {}
    for name in MODELS:
        result = _build(tmp_path, name)
        records[name] = {
            "ok": result["ok"],
            "gates": result["gates"],
            "recalc": {
                "status": result["recalc"]["status"],
                "total_formulas": result["recalc"]["total_formulas"],
                "total_errors": result["recalc"]["total_errors"],
            },
            "audit": result["audit"]["summary"],
            "manifest": mf.verify_manifest(Path(result["artifact"]))["ok"],
        }
    out = Path(__file__).resolve().parent / "fixtures" / "office" / "gates" / "gate-x-workbook.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"gate": "X", "models": records}, indent=2) + "\n", encoding="utf-8")
    assert all(record["ok"] for record in records.values()), records
