"""Render similarity for SC-012 (kit render vs a reference render)."""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from office import render_similarity

pytestmark = pytest.mark.office


def _slide(path: Path, *, shade: int = 255) -> Path:
    image = Image.new("RGB", (320, 180), (shade, shade, shade))
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 300, 60), fill=(30, 42, 74))
    draw.text((24, 80), "Revenue compounds 8%", fill=(0, 0, 0))
    image.save(path)
    return path


def test_identical_renders_score_one(tmp_path):
    left = _slide(tmp_path / "a.png")
    right = _slide(tmp_path / "b.png")
    result = render_similarity.compare([left], [right])
    assert result["median"] == 1.0
    assert result["ok"] is True


def test_median_similarity_below_threshold_fails(tmp_path):
    left = _slide(tmp_path / "a.png", shade=255)
    right = _slide(tmp_path / "b.png", shade=120)
    result = render_similarity.compare([left], [right], threshold=0.95)
    assert result["median"] < 0.95
    assert result["ok"] is False
    assert result["issues"]


def test_slide_count_mismatch_is_reported(tmp_path):
    left = [_slide(tmp_path / "a1.png"), _slide(tmp_path / "a2.png")]
    right = [_slide(tmp_path / "b1.png")]
    result = render_similarity.compare(left, right)
    assert result["ok"] is False
    assert any("count" in issue for issue in result["issues"])
