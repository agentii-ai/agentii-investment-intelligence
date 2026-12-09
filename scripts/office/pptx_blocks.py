"""Native exhibit blocks for pitch pages (FR-074, FR-081, FR-152).

Every block is built from native PowerPoint shapes and text, never an image, so
the analyst can edit it in PowerPoint. Shapes belonging to one exhibit share the
``exhibit:<type>`` name; QC counts distinct names as one exhibit per slide.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN

from . import pptx_tokens
from .pptx_objects import _emu, add_textbox

EXHIBIT_PREFIX = "exhibit:"
RELATED_PREFIX = "block:"

HORIZON_ROLE = {"near": "accent", "medium": "primary", "long": "muted"}


def _color(tokens: Mapping, role: str) -> str:
    return pptx_tokens.color(tokens, role)


def _shape(slide, kind, x, y, w, h, *, fill: str, tokens: Mapping, line: str | None = None):
    shape = slide.shapes.add_shape(kind, _emu(x), _emu(y), _emu(w), _emu(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = pptx_tokens.rgb(_color(tokens, fill))
    if line:
        shape.line.color.rgb = pptx_tokens.rgb(_color(tokens, line))
    else:
        shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def _label(slide, tokens, *, x, y, w, h, text, size_role, color_role, bold=False,
           align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False):
    return add_textbox(
        slide, x=x, y=y, w=w, h=h, text=text,
        font=pptx_tokens.font_minor(tokens),
        size_pt=pptx_tokens.role_pt(tokens, size_role),
        color=_color(tokens, color_role),
        bold=bold, align=align, anchor=anchor, italic=italic,
    )


def _name(shapes: Sequence, name: str) -> None:
    for shape in shapes:
        shape.name = name


def add_kpi_cards(
    slide,
    tokens: Mapping,
    cards: Sequence[Mapping],
    *,
    x: float = 0.55,
    y: float = 2.45,
    w: float = 12.25,
    h: float | None = None,
    columns: int = 3,
) -> int:
    """A 2x3 (or N-column) KPI card grid: value, label, optional note."""
    cards = list(cards)[:6]
    if not cards:
        return 0
    columns = max(1, min(columns, len(cards)))
    rows = (len(cards) + columns - 1) // columns
    gap = 0.25
    card_w = (w - gap * (columns - 1)) / columns
    card_h = h if h is not None else (1.85 if rows > 1 else 1.75)
    shapes = []
    for index, card in enumerate(cards):
        row, column = divmod(index, columns)
        left = x + column * (card_w + gap)
        top = y + row * (card_h + gap)
        box = _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, top, card_w, card_h,
                     fill="paper_tint", tokens=tokens, line="table_rule")
        shapes.append(box)
        value = str(card.get("value") if card.get("value") is not None else "–")
        label = str(card.get("label") or "")
        note = str(card.get("note") or "")
        value_box = _label(
            slide, tokens, x=left + 0.18, y=top + 0.18, w=card_w - 0.36, h=0.7,
            text=value, size_role="exec_governing_pt", color_role="primary", bold=True,
        )
        label_box = _label(
            slide, tokens, x=left + 0.18, y=top + 0.9, w=card_w - 0.36, h=0.4,
            text=label, size_role="pillar_body_pt", color_role="body_text",
        )
        shapes.extend([value_box, label_box])
        if note:
            note_box = _label(
                slide, tokens, x=left + 0.18, y=top + 1.32, w=card_w - 0.36, h=0.4,
                text=note, size_role="caption_pt", color_role="muted", italic=True,
            )
            shapes.append(note_box)
        _name([box, value_box, label_box] + ([note_box] if note else []), f"{EXHIBIT_PREFIX}kpi_cards")
    return len(cards)


def add_timeline(
    slide,
    tokens: Mapping,
    events: Sequence[Mapping],
    *,
    x: float = 0.85,
    y: float = 4.25,
    w: float = 11.6,
) -> int:
    """A horizontal past -> present -> future event line with horizon chips."""
    events = list(events)[:4]
    if not events:
        return 0
    shapes = [
        _shape(slide, MSO_SHAPE.RECTANGLE, x, y, w, 0.035,
               fill="table_rule", tokens=tokens)
    ]
    step = w / len(events)
    for index, event in enumerate(events):
        center = x + step * (index + 0.5)
        horizon = str(event.get("horizon") or "medium")
        role = HORIZON_ROLE.get(horizon, "primary")
        dot = _shape(slide, MSO_SHAPE.OVAL, center - 0.11, y - 0.09, 0.22, 0.22,
                     fill=role, tokens=tokens)
        label = str(event.get("observable_event") or event.get("label") or "")
        label_box = _label(
            slide, tokens, x=center - step / 2 + 0.1, y=y - 1.0, w=step - 0.2, h=0.85,
            text=label, size_role="pillar_body_pt", color_role="body_text",
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.BOTTOM,
        )
        chip = _label(
            slide, tokens, x=center - step / 2 + 0.1, y=y + 0.28, w=step - 0.2, h=0.26,
            text=horizon.upper(), size_role="caption_pt", color_role=role,
            bold=True, align=PP_ALIGN.CENTER,
        )
        shapes.extend([dot, label_box, chip])
        catalyst_type = event.get("catalyst_type")
        if catalyst_type:
            type_box = _label(
                slide, tokens, x=center - step / 2 + 0.1, y=y + 0.56, w=step - 0.2, h=0.26,
                text=str(catalyst_type).replace("_", " ").title(),
                size_role="caption_pt", color_role="muted", align=PP_ALIGN.CENTER,
            )
            shapes.append(type_box)
        _name([dot, label_box, chip] + ([type_box] if catalyst_type else []),
              f"{EXHIBIT_PREFIX}timeline")
    return len(events)


def add_bullet_cards(
    slide,
    tokens: Mapping,
    cards: Sequence[Mapping],
    *,
    x: float = 0.55,
    y: float = 2.45,
    w: float = 12.25,
    h: float = 2.35,
    count_as_exhibit: bool = True,
) -> int:
    """One to three bordered cards, each with a header and arrow bullets."""
    cards = list(cards)[:3]
    if not cards:
        return 0
    gap = 0.25
    card_w = (w - gap * (len(cards) - 1)) / len(cards)
    for index, card in enumerate(cards):
        left = x + index * (card_w + gap)
        box = _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, y, card_w, h,
                     fill="paper_tint", tokens=tokens, line="table_rule")
        title = _label(
            slide, tokens, x=left + 0.16, y=y + 0.14, w=card_w - 0.32, h=0.3,
            text=str(card.get("title") or ""), size_role="pillar_title_pt",
            color_role="accent", bold=True,
        )
        bullets = [str(item) for item in card.get("bullets") or [] if str(item).strip()]
        body = _label(
            slide, tokens, x=left + 0.16, y=y + 0.5, w=card_w - 0.32, h=h - 0.62,
            text="\n".join(f"›  {item}" for item in bullets),
            size_role="pillar_body_pt", color_role="body_text",
        )
        name = f"{EXHIBIT_PREFIX}bullet_cards" if count_as_exhibit else f"{RELATED_PREFIX}bullet_cards"
        _name([box, title, body], name)
    return len(cards)


def add_flow_diagram(
    slide,
    tokens: Mapping,
    steps: Sequence[str],
    *,
    x: float = 0.55,
    y: float = 3.55,
    w: float = 12.25,
    h: float = 1.35,
) -> int:
    """A native left-to-right flow of up to four labelled boxes."""
    steps = [str(step) for step in steps if str(step).strip()][:4]
    if not steps:
        return 0
    gap = 0.45
    box_w = (w - gap * (len(steps) - 1)) / len(steps)
    for index, step in enumerate(steps):
        left = x + index * (box_w + gap)
        box = _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, y, box_w, h,
                     fill="paper_tint", tokens=tokens, line="table_rule")
        text = _label(
            slide, tokens, x=left + 0.12, y=y + 0.12, w=box_w - 0.24, h=h - 0.24,
            text=step, size_role="pillar_body_pt", color_role="body_text",
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
        )
        _name([box, text], f"{EXHIBIT_PREFIX}diagram")
        if index < len(steps) - 1:
            arrow = _shape(slide, MSO_SHAPE.RIGHT_ARROW, left + box_w + 0.1, y + h / 2 - 0.12,
                           0.25, 0.24, fill="accent", tokens=tokens)
            arrow.name = f"{EXHIBIT_PREFIX}diagram"
    return len(steps)


def add_ask_strip(
    slide,
    tokens: Mapping,
    ask: Mapping,
    *,
    x: float = 0.55,
    y: float = 2.45,
    w: float = 12.25,
    h: float = 1.1,
    count_as_exhibit: bool = True,
) -> int:
    """Target price, upside, horizon and action as four native tiles."""
    upside = ask.get("upside_pct")
    if isinstance(upside, (int, float)):
        upside_text = f"{upside:.0f}%" if abs(upside) >= 1 else f"{upside:.0%}"
    else:
        upside_text = "–"
    target = ask.get("target_price")
    if isinstance(target, (int, float)):
        target_text = f"${float(target):,.0f}" if float(target).is_integer() else f"${float(target):,.2f}"
    else:
        target_text = "–"
    tiles = [
        ("Target price", target_text),
        ("Upside", upside_text),
        ("Horizon", str(ask.get("horizon") or "").title()),
        ("Action", str(ask.get("action") or "").upper()),
    ]
    gap = 0.2
    tile_w = (w - gap * (len(tiles) - 1)) / len(tiles)
    for index, (label, value) in enumerate(tiles):
        left = x + index * (tile_w + gap)
        box = _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, left, y, tile_w, h,
                     fill="paper_tint", tokens=tokens, line="table_rule")
        value_box = _label(
            slide, tokens, x=left + 0.14, y=y + 0.12, w=tile_w - 0.28, h=0.46,
            text=value, size_role="takeaway_pt", color_role="primary", bold=True,
        )
        label_box = _label(
            slide, tokens, x=left + 0.14, y=y + 0.62, w=tile_w - 0.28, h=0.3,
            text=label, size_role="caption_pt", color_role="muted",
        )
        name = f"{EXHIBIT_PREFIX}ask" if count_as_exhibit else f"{RELATED_PREFIX}ask"
        _name([box, value_box, label_box], name)
    return len(tiles)


def add_consensus_callout(
    slide,
    tokens: Mapping,
    text: str,
    *,
    x: float = 0.55,
    y: float = 1.98,
    w: float = 12.2,
    h: float = 0.52,
) -> None:
    """A tinted 'consensus vs our view' callout under the thesis takeaway."""
    box = _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h,
                 fill="paper_tint", tokens=tokens, line="accent")
    label = _label(
        slide, tokens, x=x + 0.16, y=y + 0.06, w=1.7, h=h - 0.12,
        text="CONSENSUS", size_role="caption_pt", color_role="accent", bold=True,
        anchor=MSO_ANCHOR.MIDDLE,
    )
    body = _label(
        slide, tokens, x=x + 1.9, y=y + 0.06, w=w - 2.06, h=h - 0.12,
        text=text, size_role="pillar_body_pt", color_role="body_text",
        anchor=MSO_ANCHOR.MIDDLE,
    )
    _name([box, label, body], f"{RELATED_PREFIX}consensus")


def add_footnotes(
    slide,
    tokens: Mapping,
    footnotes: Sequence[str],
    *,
    x: float = 0.55,
    y: float = 6.72,
    w: float = 10.6,
) -> int:
    notes = [str(note) for note in footnotes if str(note).strip()]
    for index, note in enumerate(notes):
        top = y - (len(notes) - 1 - index) * 0.18
        box = _label(
            slide, tokens, x=x, y=top, w=w, h=0.17,
            text=note, size_role="footer_pt", color_role="muted",
        )
        box.name = f"{RELATED_PREFIX}footnote"
    return len(notes)
