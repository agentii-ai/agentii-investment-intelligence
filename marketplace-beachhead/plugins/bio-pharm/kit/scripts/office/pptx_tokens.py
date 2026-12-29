"""Design-token resolution for native PPTX (FR-150–FR-157).

The token file is shared with 072: the deck uses 072's type/colour roles at the
4/3 scale on a 13.333 x 7.5 in canvas. Every colour, font and size used by the
builder must resolve to a declared token; an undeclared value fails.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Mapping

import jsonschema

from .paths import UsageError, contracts_dir, kit_root

TOKEN_PATH = "templates/design-tokens.json"
FIRM_TOKEN_PATH = "templates/design-tokens.firm.json"
SCHEMA_NAME = "design-tokens.schema.json"
SCALE = 1.333333
EMU_PER_PT = 12700


def token_path(mode: str = "default") -> Path:
    relative = FIRM_TOKEN_PATH if mode == "firm-brand" else TOKEN_PATH
    path = kit_root() / relative
    if mode == "firm-brand" and not path.is_file():
        raise UsageError(f"firm-brand tokens not found: {relative}")
    return path


def load_tokens(path: str | Path | None = None, mode: str = "default") -> dict:
    path = Path(path) if path else token_path(mode)
    if not path.is_file():
        raise UsageError(f"design tokens not found: {path}")
    try:
        tokens = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UsageError(f"design tokens are not valid JSON: {exc}") from exc
    schema_path = contracts_dir() / SCHEMA_NAME
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    try:
        jsonschema.Draft202012Validator(schema).validate(tokens)
    except jsonschema.ValidationError as exc:
        location = "/".join(str(part) for part in exc.absolute_path) or "<root>"
        raise UsageError(f"design tokens violate the schema at {location}: {exc.message}") from exc
    return tokens


def _require(mapping: Mapping, key: str, context: str):
    if key not in mapping:
        raise UsageError(f"undeclared token: {context}.{key}")
    return mapping[key]


def color(tokens: Mapping, role: str) -> str:
    return str(_require(tokens["color"], role, "color"))


def role_pt(tokens: Mapping, role: str) -> float:
    return float(_require(tokens["deck"]["roles"], role, "deck.roles"))


def deck_spacing(tokens: Mapping, role: str) -> float:
    return float(_require(tokens["deck"]["spacing"], role, "deck.spacing"))


def pt_to_emu(points: float) -> int:
    return int(round(float(points) * EMU_PER_PT))


def pt_to_in(points: float) -> float:
    return float(points) / 72.0


def scaled_pt(tokens: Mapping, points: float) -> float:
    return round(float(points) * float(tokens["pptx"]["scale"]), 3)


def font_major(tokens: Mapping) -> str:
    return str(tokens["font"]["major"])


def font_minor(tokens: Mapping) -> str:
    return str(tokens["font"]["minor"])


def substitute(tokens: Mapping, font_name: str) -> str:
    substitutions = tokens["pptx"].get("font_substitutions") or {}
    return substitutions.get(font_name, font_name)


def theme_colors(tokens: Mapping) -> dict[str, str]:
    return dict(tokens["pptx"]["theme_color_slots"])


def chart_palette(tokens: Mapping) -> list[str]:
    return list(tokens["pptx"]["chart_palette"])


def rgb(hex_color: str) -> "object":
    from pptx.dml.color import RGBColor

    value = str(hex_color).lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", value):
        raise UsageError(f"not a hex colour: {hex_color}")
    return RGBColor.from_string(value.upper())


def slide_size(tokens: Mapping) -> tuple[int, int]:
    return (
        pt_to_emu(tokens["pptx"]["width_pt"]),
        pt_to_emu(tokens["pptx"]["height_pt"]),
    )


def validate_usage(tokens: Mapping, *, fonts: list[str], colors: list[str], sizes: list[float]) -> list[str]:
    """Return issues for any font/colour/size not present in the token set."""
    issues = []
    allowed_fonts = {str(tokens["font"]["major"]), str(tokens["font"]["minor"])}
    substitutions = set((tokens["pptx"].get("font_substitutions") or {}).values())
    allowed_fonts |= substitutions
    for font in fonts:
        if font not in allowed_fonts:
            issues.append(f"design-conformance: undeclared font {font}")
    allowed_colors = {value.upper().lstrip("#") for value in tokens["color"].values() if isinstance(value, str)}
    allowed_colors |= {value.upper().lstrip("#") for value in theme_colors(tokens).values()}
    allowed_colors |= {value.upper().lstrip("#") for value in chart_palette(tokens)}
    for value in colors:
        if value.upper().lstrip("#") not in allowed_colors:
            issues.append(f"design-conformance: undeclared colour {value}")
    declared_sizes = set(tokens["deck"]["roles"].values()) | {tokens["deck"]["title_pt"], tokens["deck"]["body_pt"], tokens["deck"]["label_pt"]}
    declared_sizes |= {value for value in (tokens.get("type_scale") or {}).values() if isinstance(value, (int, float))}
    scale = float(tokens["pptx"]["scale"])
    declared_sizes |= {round(value * scale, 2) for value in declared_sizes}
    allowed = {round(float(value), 1) for value in declared_sizes}
    for size in sizes:
        if round(float(size), 1) not in allowed:
            issues.append(f"design-conformance: undeclared type size {size}pt")
    return issues


def token_hash(tokens: Mapping) -> str:
    import hashlib

    payload = json.dumps(tokens, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()
