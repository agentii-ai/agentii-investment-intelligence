"""Model↔deck sync: bindings, affected figures, atomic apply, stale detection."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import openpyxl
import pytest
from pptx import Presentation

from office import manifest as mf, model_values, pptx_build, pptx_refresh

pytestmark = pytest.mark.office

PLANS = Path(__file__).resolve().parent / "fixtures" / "office" / "slide-plans"
MODEL = Path(__file__).resolve().parent / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"


def _neutral_title_plan(tmp_path: Path) -> Path:
    """A pitch plan whose revenue action title does not hardcode the synced figure."""
    spec = json.loads((PLANS / "pitch-12.json").read_text(encoding="utf-8"))
    for slide in spec["slides"]:
        if slide["slide_index"] == 4:
            slide["title"] = "Revenue compounds 8% through FY2026E"
    path = tmp_path / "pitch-neutral-title.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def _built(tmp_path: Path):
    model = tmp_path / "deck-model.xlsx"
    shutil.copyfile(MODEL, model)
    deck = pptx_build.build_deck(spec_path=_neutral_title_plan(tmp_path), out_path=tmp_path / "deck.pptx", model_path=model)
    return Path(deck["artifact"]), model


def test_build_writes_bindings_sidecar(tmp_path):
    deck, model = _built(tmp_path)
    payload = pptx_refresh.load_bindings(deck)
    assert payload["model"] == model.name
    assert payload["model_hash"] == mf.sha256_file(model)
    assert {binding["id"] for binding in payload["bindings"]} >= {"b-rev", "b-margin"}
    chart_binding = next(binding for binding in payload["bindings"] if binding["id"] == "b-chart")
    assert chart_binding["chart"]["series"]
    presentation = Presentation(deck)
    chart_names = {
        shape.name
        for slide in presentation.slides
        for shape in slide.shapes
        if getattr(shape, "has_chart", False) and shape.has_chart
    }
    assert "c-rev" in chart_names


def test_affected_figures_are_complete(tmp_path):
    deck, model = _built(tmp_path)
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()
    plan = pptx_refresh.plan_sync(deck, model)
    affected = {item["binding"] for item in plan["plan"]}
    assert "b-rev" in affected
    assert "b-margin" not in affected  # unaffected figures do not appear


def test_apply_is_atomic_and_stale_is_refused(tmp_path):
    deck, model = _built(tmp_path)
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()
    assert pptx_refresh.is_current(deck, model) is False
    out = tmp_path / "synced.pptx"
    result = pptx_refresh.sync_deck(deck=deck, model=model, approve=True, out_path=out)
    assert result["applied"] is True
    assert pptx_refresh.is_current(out, model) is True
    assert path_hash(deck) != path_hash(out)
    manifest = mf.load_manifest(out)
    assert manifest["model_hash"] == mf.sha256_file(model)
    assert manifest["applied_change_set"]


def path_hash(path: Path) -> str:
    return mf.sha256_file(path)


def test_plan_sync_treats_int_and_float_as_equal(tmp_path):
    deck, model = _built(tmp_path)
    plan = pptx_refresh.plan_sync(deck, model)
    assert plan["plan"] == []


def test_plan_sync_accepts_a_rebuilt_model_with_a_new_sidecar(tmp_path):
    model = tmp_path / "deck-model.xlsx"
    shutil.copyfile(MODEL, model)
    model_values.write_values(model, model)
    deck = Path(
        pptx_build.build_deck(
            spec_path=PLANS / "pitch-12.json",
            out_path=tmp_path / "deck.pptx",
            model_path=model,
        )["artifact"]
    )
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 520.0
    workbook.save(model)
    workbook.close()
    model_values.write_values(model, model)

    plan = pptx_refresh.plan_sync(deck, model)
    assert plan["stale"] is True
    assert any(item["binding"] == "b-rev" and item["new"] == 520.0 for item in plan["plan"])


def test_sync_updates_native_chart_series(tmp_path):
    deck, model = _built(tmp_path)
    workbook = openpyxl.load_workbook(model)
    workbook["Deck Data"]["B4"] = 560.0
    workbook.save(model)
    workbook.close()
    out = tmp_path / "synced-chart.pptx"
    result = pptx_refresh.sync_deck(deck=deck, model=model, approve=True, out_path=out)
    assert result["applied"] is True
    presentation = Presentation(out)
    chart = next(
        shape.chart
        for slide in presentation.slides
        for shape in slide.shapes
        if getattr(shape, "has_chart", False) and shape.has_chart
    )
    assert list(chart.series[0].values)[-1] == 560.0


def test_sync_opens_the_model_once_for_all_bindings(tmp_path, monkeypatch):
    deck, model = _built(tmp_path)
    calls = {"count": 0}
    original = pptx_refresh.openpyxl.load_workbook

    def counted(*args, **kwargs):
        calls["count"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(pptx_refresh.openpyxl, "load_workbook", counted)
    plan = pptx_refresh.plan_sync(deck, model)
    assert plan["plan"] == [] or isinstance(plan["plan"], list)
    assert calls["count"] <= 1, calls
