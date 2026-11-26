"""072-vs-073 render comparison path (T201)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from office import design_parity, manifest as mf

KIT = Path(__file__).resolve().parents[1]
SPEC = KIT / "tests" / "fixtures" / "office" / "slide-plans" / "pitch-12.json"
MODEL = KIT / "tests" / "fixtures" / "office" / "workbooks" / "deck-model.xlsx"
EVIDENCE = KIT / "tests" / "fixtures" / "office" / "gates" / "gate-o-parity.json"


def test_render_pair_compares_normalized_pngs(tmp_path, monkeypatch):
    html = tmp_path / "deck-072.html"
    html.write_text("<html>deck</html>", encoding="utf-8")
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"placeholder")

    def fake_render_deck(thesis, out=None):
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        for index in (1, 2):
            Image.new("RGB", (40, 25), (30, 42, 74)).save(out / f"slide-{index}.png")
        return {"slide_count": 2}

    def fake_render_artifact(path, *, format, out_dir):
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        pngs = []
        for index in (1, 2):
            target = out / f"slide-{index}.png"
            Image.new("RGB", (40, 25), (30, 42, 74)).save(target)
            pngs.append(str(target))
        return {"ok": True, "status": "rendered", "pngs": pngs, "pdf": None}

    monkeypatch.setattr(design_parity, "_render_report_module", lambda: SimpleNamespace(render_deck=fake_render_deck))
    monkeypatch.setattr("office.render.render_artifact", fake_render_artifact)
    result = design_parity.render_pair(html, pptx, tmp_path / "pair")
    assert result["status"] == "rendered"
    assert result["ok"] is True
    assert result["comparison"]["median"] == 1.0


def _renderers_available() -> bool:
    chrome = os.environ.get("CHROME_BIN") or str(
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    )
    return (
        Path(chrome).is_file()
        and shutil.which("pdfinfo") is not None
        and shutil.which("pdftoppm") is not None
        and shutil.which("soffice") is not None
    )


def test_real_072_and_073_renders_meet_the_cross_format_floor(tmp_path):
    if not _renderers_available():
        pytest.skip("Chrome, poppler or LibreOffice is unavailable")
    result = design_parity.measure_spec_parity(SPEC, MODEL, tmp_path / "parity")
    assert result["status"] == "rendered", result.get("reason")
    comparison = result["comparison"]
    assert comparison["slides"] == 12
    assert comparison["median"] >= design_parity.CROSS_FORMAT_THRESHOLD
    assert comparison["ok"] is True


def test_parity_evidence_matches_the_current_slide_plan():
    record = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    assert record["status"] == "rendered"
    assert record["threshold"] == design_parity.CROSS_FORMAT_THRESHOLD
    assert record["spec_hash"] == mf.sha256_file(SPEC)
    assert record["comparison"]["slides"] == 12
    assert record["comparison"]["median"] >= record["threshold"]
    assert record["ok"] is True
