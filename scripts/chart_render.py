#!/usr/bin/env python3
"""chart_render.py — static SVG chart rendering for the print-first report (Q48).

The standard thesis chart set: football field (valuation range), scenario tree,
KPI trends, ROIC-WACC scatter, peer comparison bars. Rendered by Python →
SVG → base64 inline. No CDN, no runtime JS dependency — the report must print
offline at any DPI. (Dashboard interactivity is a SEPARATE template family.)
"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path


def _brand_colors() -> dict:
    """FR-077: charts read the same token file as the report and deck.

    Fallbacks keep the module usable from a bare checkout; the token file is the
    source when present, so a palette change cannot leave charts on old colours.
    """
    colors = {
        "primary": "#dcaf3e",
        "accent": "#1e2a4a",
        "accent_foreground": "#f0ede3",
        "rule": "#3D5080",
        "muted": "#6B6880",
    }
    token_file = (Path(__file__).resolve().parents[1] / "plugins" / "vertical-plugins"
                  / "scenarios" / "templates" / "design-tokens.json")
    try:
        values = json.loads(token_file.read_text(encoding="utf-8"))["color"]
    except (OSError, ValueError, KeyError):
        return colors
    for key in colors:
        if isinstance(values.get(key), str):
            colors[key] = values[key]
    return colors


_BRAND = _brand_colors()
GOLD = _BRAND["primary"]
NAVY = _BRAND["accent"]
CREAM = _BRAND["accent_foreground"]
RULE = _BRAND["rule"]
MUTED = _BRAND["muted"]

try:
    import matplotlib
    matplotlib.use("Agg")  # headless
    import matplotlib.pyplot as plt
    HAVE_MPL = True
except ImportError:
    HAVE_MPL = False


def _check_points(kind: str, data: dict) -> None:
    """Spec 072 T054: a chart with fewer than three points is not a trend.

    It is a line between two values wearing a chart's clothes, and it hides the
    fact that no series was measured. Degenerate charts fail loudly rather than
    rendering something a reader will over-read.
    """
    if kind in ("kpi_trend", "scatter"):
        if len(data.get("x", []) or []) < 3 or len(data.get("x", [])) != len(data.get("y", [])):
            raise ValueError(f"{kind} needs >= 3 x/y points to be a chart")
    elif kind == "peer_bars":
        if len(data.get("labels", []) or []) < 3 or \
                len(data.get("labels", [])) != len(data.get("values", [])):
            raise ValueError("peer_bars needs >= 3 label/value pairs")


def render_svg(chart_kind: str, data: dict, *, viewport: str = "portrait") -> str:
    """Returns an SVG string for one of the standard chart kinds.

    `viewport` is `portrait` (letter report) or `slide` (16:9 deck); the same data
    path feeds both, and the deck reuses the chart at slide scale. When matplotlib
    is unavailable (thin environments), falls back to a minimal hand-built SVG so
    the pipeline degrades gracefully rather than failing the report.
    """
    _check_points(chart_kind, data)
    if HAVE_MPL:
        return _mpl(chart_kind, data, viewport=viewport)
    return _fallback_svg(chart_kind, data, viewport=viewport)


def _mpl(kind: str, data: dict, *, viewport: str = "portrait") -> str:
    figsize = (10.0, 4.4) if viewport == "slide" else (6.4, 2.6)
    fig, ax = plt.subplots(figsize=figsize)
    if kind == "football_field":
        labels, lows, highs = data["labels"], data["lows"], data["highs"]
        for i, (lo, hi) in enumerate(zip(lows, highs)):
            ax.barh(i, hi - lo, left=lo, height=0.5, color=GOLD)
        ax.set_yticks(range(len(labels)))
        ax.set_yticklabels(labels, fontsize=8)
    elif kind == "peer_bars":
        ax.bar(data["labels"], data["values"], color=NAVY)
        ax.tick_params(axis="x", rotation=45, labelsize=7)
    elif kind == "kpi_trend":
        ax.plot(data["x"], data["y"], color=NAVY)
    elif kind == "scatter":
        ax.scatter(data["x"], data["y"], s=18, color=GOLD)
    elif kind == "scenario_tree":
        for parent, child in data.get("edges", []):
            ax.annotate("", xy=child, xytext=parent,
                        arrowprops={"arrowstyle": "->", "color": NAVY})
    else:
        raise ValueError(f"unknown chart kind: {kind}")
    ax.spines[["top", "right"]].set_visible(False)
    if data.get("title"):
        ax.set_title(str(data["title"]), fontsize=10 if viewport != "slide" else 12,
                     loc="left")
    if data.get("x_label"):
        ax.set_xlabel(str(data["x_label"]), fontsize=8)
    if data.get("y_label"):
        ax.set_ylabel(str(data["y_label"]), fontsize=8)
    provenance = " · ".join(x for x in (
        f"Units: {data['units']}" if data.get("units") else "",
        f"Source: {data['source']}" if data.get("source") else "") if x)
    if provenance:
        fig.text(0.01, 0.01, provenance, fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 1) if provenance else None)
    import io

    buf = io.BytesIO()
    fig.savefig(buf, format="svg")
    plt.close(fig)
    return buf.getvalue().decode("utf-8")


def _fallback_svg(kind: str, data: dict, *, viewport: str = "portrait") -> str:
    """Deterministic offline SVG for every chart kind.

    The matplotlib path is preferred, but this kit runs on hosts where it is
    broken; a fallback that draws an empty box for three of five kinds would ship
    blank exhibits. So every kind is drawn here, at portrait or slide scale, with
    the title, axis labels, units and source the contract requires (T054).
    """
    import html as _h
    w, h = (1000, 360) if viewport == "slide" else (600, 260)
    left, right = 48, w - 16
    top, bottom = 34, h - 34
    plot_h = bottom - top
    parts: list[str] = []

    def esc(v: object) -> str:
        return _h.escape(str(v))

    def x_at(frac: float) -> float:
        return left + frac * (right - left)

    def y_at(frac: float) -> float:
        return bottom - frac * plot_h

    if kind == "peer_bars":
        labels = [str(x) for x in data.get("labels", [])]
        values = [float(v) for v in data.get("values", [])]
        vmax = max((abs(v) for v in values), default=1.0) or 1.0
        n = max(len(labels), 1)
        step = (right - left) / n
        for i, (label, v) in enumerate(zip(labels, values)):
            bh = abs(v) / vmax * plot_h
            x = left + i * step + step * 0.15
            parts.append(f'<rect x="{x:.1f}" y="{bottom - bh:.1f}" '
                         f'width="{step * 0.7:.1f}" height="{bh:.1f}" fill="{NAVY}"/>')
            parts.append(f'<text x="{x + step * 0.35:.1f}" y="{bottom + 14}" '
                         f'text-anchor="middle" font-size="9" fill="{NAVY}">'
                         f'{esc(label)}</text>')
    elif kind in ("kpi_trend", "scatter"):
        xs = [float(v) for v in (data.get("x") or [])]
        ys = [float(v) for v in (data.get("y") or [])]
        if len(xs) >= 3 and len(xs) == len(ys):
            xlo, xhi = min(xs), max(xs)
            ylo, yhi = min(ys), max(ys)
            xspan = max(xhi - xlo, 1e-9)
            yspan = max(yhi - ylo, 1e-9)
            pts = [(x_at((x - xlo) / xspan), y_at((y - ylo) / yspan))
                   for x, y in zip(xs, ys)]
            if kind == "kpi_trend":
                poly = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
                parts.append(f'<polyline points="{poly}" fill="none" '
                             f'stroke="{NAVY}" stroke-width="2.5"/>')
            for px, py in pts:
                parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.5" '
                             f'fill="{GOLD}"/>')
    elif kind == "football_field":
        labels = [str(x) for x in data.get("labels", [])]
        lows = [float(v) for v in data.get("lows", [])]
        highs = [float(v) for v in data.get("highs", [])]
        if labels and len(lows) == len(highs) == len(labels):
            lo, hi = min(lows), max(highs)
            span = max(hi - lo, 1e-9)
            row = plot_h / max(len(labels), 1)
            for i, (label, l, hgh) in enumerate(zip(labels, lows, highs)):
                x1, x2 = x_at((l - lo) / span), x_at((hgh - lo) / span)
                y = top + row * (i + 0.5)
                parts.append(f'<rect x="{x1:.1f}" y="{y - row * 0.2:.1f}" '
                             f'width="{max(x2 - x1, 1):.1f}" height="{row * 0.4:.1f}" '
                             f'fill="{GOLD}"/>')
                parts.append(f'<text x="{left - 4}" y="{y + 3:.1f}" '
                             f'text-anchor="end" font-size="8" fill="{NAVY}">'
                             f'{esc(label)}</text>')
    elif kind == "scenario_tree":
        edges = data.get("edges") or []
        coords = [p for edge in edges for p in edge]
        if coords:
            xs = [float(p[0]) for p in coords]
            ys = [float(p[1]) for p in coords]
            xlo, xhi = min(xs), max(xs)
            ylo, yhi = min(ys), max(ys)
            xspan, yspan = max(xhi - xlo, 1e-9), max(yhi - ylo, 1e-9)
            def pt(p):
                return (x_at((float(p[0]) - xlo) / xspan),
                        y_at((float(p[1]) - ylo) / yspan))
            for parent, child in edges:
                px, py = pt(parent)
                cx, cy = pt(child)
                parts.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{cx:.1f}" '
                             f'y2="{cy:.1f}" stroke="{RULE}" stroke-width="1.5"/>')
                parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" '
                             f'fill="{NAVY}"/>')

    def label(text: object, x: float, y: float, *, anchor: str = "start",
              size: int = 9, fill: str = NAVY, weight: str = "normal") -> None:
        parts.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
                     f'font-size="{size}" fill="{fill}" font-weight="{weight}">'
                     f'{esc(text)}</text>')

    if data.get("title"):
        label(data["title"], left, 18, size=12, weight="bold")
    if data.get("x_label"):
        label(data["x_label"], (left + right) / 2, h - 12, anchor="middle", size=8)
    if data.get("y_label"):
        label(data["y_label"], 8, top - 4, size=8)
    provenance = " · ".join(x for x in (
        f"Units: {data['units']}" if data.get("units") else "",
        f"Source: {data['source']}" if data.get("source") else "") if x)
    if provenance:
        label(provenance, left, h - 2, size=7, fill="{MUTED}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" fill="{CREAM}"/>'
            + "".join(parts) + "</svg>")


def to_data_uri(svg: str) -> str:
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def to_image_uri(path: Path) -> str:
    """data: URI for a RASTER asset the thesis fetched for itself (filing figures).

    Deliberately narrow: this is the only place a report reads a non-generated
    image, and it exists because filer-embedded figures have no URL to point at
    — agentii serves them inline in the exhibit HTML, so they arrive as bytes on
    disk or not at all. Nothing here fetches; the assembler stays offline and the
    asset is a pinned source like any other markdown file.

    The mime is sniffed from MAGIC BYTES, never the extension: an asset whose
    name disagrees with its content must fail loudly rather than be mislabelled
    into a print artifact.
    """
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xd8\xff"):
        fmt = "jpeg"
    elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
        fmt = "png"
    else:
        raise ValueError(
            f"unsupported image asset {path.name}: not JPEG or PNG by magic bytes")
    return f"data:image/{fmt};base64,{base64.b64encode(raw).decode('ascii')}"


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    p = argparse.ArgumentParser(description="Static SVG chart renderer (Q48)")
    p.add_argument("--kind", required=True)
    p.add_argument("--data", required=True, help="JSON payload for the chart kind")
    args = p.parse_args(argv)
    svg = render_svg(args.kind, json.loads(args.data))
    print(to_data_uri(svg) if "--data-uri" in (argv or []) else svg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
