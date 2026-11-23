"""072/073 design parity: one token source, two renderers (FR-150–FR-157).

072 renders HTML slides from `deck-report.html`; 073 renders native PPTX. Both
consume the same token document. This module injects the token CSS variables into
072's template and normalises the two outputs for a side-by-side comparison.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

from .paths import UsageError, kit_root

TEMPLATE_072 = "plugins/vertical-plugins/scenarios/templates/deck-report.html"
TOKENS_MARKER = "/* @design-tokens */"
SLIDES_MARKER = "<!-- DECK_SLIDES -->"


def css_variables(tokens: Mapping) -> str:
    lines = [":root {"]
    for role, value in tokens["color"].items():
        lines.append(f"  --color-{role.replace('_', '-')}: {value};")
    for role, value in tokens["font"].items():
        if isinstance(value, str):
            lines.append(f"  --font-{role}: {value};")
    for role, value in tokens["deck"]["roles"].items():
        lines.append(f"  --{role.replace('_', '-')}: {value}pt;")
    for role, value in tokens["deck"]["spacing"].items():
        lines.append(f"  --{role.replace('_', '-')}: {value}pt;")
    lines.append("}")
    return "\n".join(lines)


def _default_slides(tokens: Mapping, title: str) -> str:
    return f"""
<section class="slide cover">
  <div class="cover-logo-wordmark">AGENTII</div>
  <h1 class="cover-title">{title}</h1>
  <div class="cover-dateline">Design parity fixture</div>
</section>
<section class="slide disclaimer">
  <h2>Important information</h2>
  <p>For discussion only. Not investment advice.</p>
</section>
"""


def render_072_deck(tokens: Mapping, out_path: str | Path, *, title: str = "Design parity", slides_html: str | None = None) -> Path:
    """Regenerate 072's HTML deck with the provided token document."""
    template_path = kit_root() / TEMPLATE_072
    if not template_path.is_file():
        raise UsageError(f"072 deck template not found: {TEMPLATE_072}")
    html = template_path.read_text(encoding="utf-8")
    if TOKENS_MARKER not in html or SLIDES_MARKER not in html:
        raise UsageError("072 deck template is missing its injection markers")
    html = html.replace(TOKENS_MARKER, css_variables(tokens))
    html = html.replace(SLIDES_MARKER, slides_html or _default_slides(tokens, title))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


def normalized(tokens: Mapping) -> dict:
    """The comparable surface shared by the HTML and PPTX renderers."""
    return {
        "primary": tokens["color"]["primary"].lower(),
        "accent": tokens["color"]["accent"].lower(),
        "paper": tokens["color"]["paper"].lower(),
        "body_text": tokens["color"]["body_text"].lower(),
        "font_body": tokens["font"]["body"],
        "font_mono": tokens["font"]["mono"],
        "slide_width_pt": tokens["deck"]["slide_width_pt"],
        "slide_height_pt": tokens["deck"]["slide_height_pt"],
        "title_pt": tokens["deck"]["title_pt"],
        "body_pt": tokens["deck"]["body_pt"],
        "margin_pt": tokens["deck"]["margin_pt"],
    }


def compare(tokens_a: Mapping, tokens_b: Mapping) -> dict:
    left = normalized(tokens_a)
    right = normalized(tokens_b)
    differences = {key: {"a": left[key], "b": right[key]} for key in left if left[key] != right[key]}
    return {"match": not differences, "differences": differences, "surface": left}
