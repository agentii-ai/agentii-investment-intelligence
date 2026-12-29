"""Render similarity for deck fidelity (SC-012).

The kit renders the deck with LibreOffice; the acceptance workstation renders the
same file with PowerPoint. This module compares the two image sets slide by slide
and reports the median similarity. A missing reference is never treated as a pass.
"""
from __future__ import annotations

import statistics
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageChops, ImageStat

from .paths import UsageError

DEFAULT_THRESHOLD = 0.95


def slide_similarity(left: str | Path, right: str | Path) -> float:
    """Return 1.0 for identical renders, 0.0 for maximally different ones."""
    try:
        first = Image.open(left).convert("RGB")
        second = Image.open(right).convert("RGB")
    except (OSError, ValueError) as exc:
        raise UsageError(f"render cannot be opened: {exc}") from exc
    width = min(first.width, second.width)
    height = min(first.height, second.height)
    if not width or not height:
        raise UsageError("render has zero dimensions")
    first = first.resize((width, height))
    second = second.resize((width, height))
    difference = ImageChops.difference(first, second)
    channel_means = ImageStat.Stat(difference).mean
    mean = sum(channel_means) / (len(channel_means) * 255)
    return max(0.0, 1.0 - mean)


def _images(directory: str | Path) -> list[Path]:
    path = Path(directory)
    if not path.is_dir():
        raise UsageError(f"render directory not found: {path}")
    return sorted(item for item in path.glob("*.png") if item.is_file())


def compare(
    kit_renders: Sequence[str | Path],
    reference_renders: Sequence[str | Path],
    *,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict:
    """Compare two ordered PNG sets and return median similarity and issues."""
    kit = [Path(item) for item in kit_renders]
    reference = [Path(item) for item in reference_renders]
    issues: list[str] = []
    if len(kit) != len(reference):
        issues.append(
            f"visual-render: slide count mismatch: {len(kit)} kit slides vs {len(reference)} reference slides"
        )
    pairs = list(zip(kit, reference))
    scores = [slide_similarity(left, right) for left, right in pairs]
    median = statistics.median(scores) if scores else 0.0
    if pairs and median < threshold:
        issues.append(
            f"visual-render: median slide similarity {median:.3f} is below {threshold:.3f}"
        )
    return {
        "ok": not issues,
        "median": round(median, 4),
        "slides": len(pairs),
        "threshold": threshold,
        "scores": [round(score, 4) for score in scores],
        "issues": issues,
    }


def compare_directories(
    kit_dir: str | Path,
    reference_dir: str | Path,
    *,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict:
    return compare(_images(kit_dir), _images(reference_dir), threshold=threshold)
