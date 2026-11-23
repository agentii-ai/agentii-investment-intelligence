"""Spec 072 branding — the report and deck use the agentii.ai palette.

The owner's requirement (2026-11-13): `publisher@agentii.ai` is the contact in
the PDF and the deck, and the colour theme must match www.agentii.ai. The website
palette is the source of truth (`apps/web/styles/main.css` + `tailwind.config.js`):
gold #DCAF3E, navy #1E2A4A, ink #080B14, warm #F0EDE3, navy-600 #3D5080,
warm-500 #6B6880, paper #FAF8F4, body text #4A4760, rule #D8D4C8.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

TOKENS = ROOT / "plugins" / "vertical-plugins" / "scenarios" / "templates" / "design-tokens.json"
REPORT = ROOT / "plugins" / "vertical-plugins" / "scenarios" / "templates" / "thesis-report.html"
DECK = ROOT / "plugins" / "vertical-plugins" / "scenarios" / "templates" / "deck-report.html"
PUBLISHER = "publisher@agentii.ai"


def test_core_palette_matches_the_website():
    color = json.loads(TOKENS.read_text(encoding="utf-8"))["color"]
    expected = {
        "primary": "#dcaf3e",
        "accent": "#1e2a4a",
        "primary_foreground": "#080b14",
        "accent_foreground": "#f0ede3",
        "rule": "#3d5080",
        "muted": "#6b6880",
        "muted_on_dark": "#b5b0a5",
        "paper": "#faf8f4",
        "paper_tint": "#f4f1ea",
        "body_text": "#4a4760",
        "table_rule": "#d8d4c8",
    }
    for key, value in expected.items():
        assert str(color.get(key, "")).lower() == value, f"{key} drifted from the website palette"


def test_report_template_carries_the_publisher_email():
    html = REPORT.read_text(encoding="utf-8")
    assert PUBLISHER in html
    assert "hello@agentii.xyz" not in html


def test_report_template_injects_tokens_after_its_fallbacks():
    html = REPORT.read_text(encoding="utf-8")
    marker = html.index("/* @design-tokens */")
    root = html.index(":root")
    assert root < marker, "the static :root block must not override injected tokens"


def test_report_uses_token_variables_for_brand_lines():
    html = REPORT.read_text(encoding="utf-8")
    for var in ("--rule", "--muted", "--muted-on-dark", "--body-text"):
        assert f"var({var}" in html, f"report template does not consume {var}"


def test_deck_template_consumes_the_shared_palette():
    html = DECK.read_text(encoding="utf-8")
    assert "/* @design-tokens */" in html
    for var in ("--color-rule", "--color-muted", "--color-paper",
                "--color-paper-tint", "--color-body-text", "--color-table-rule"):
        assert f"var({var}" in html, f"deck template does not consume {var}"
    assert "#555" not in html


def test_charts_read_the_same_token_file():
    import chart_render
    color = json.loads(TOKENS.read_text(encoding="utf-8"))["color"]
    assert chart_render.GOLD.lower() == color["primary"].lower()
    assert chart_render.NAVY.lower() == color["accent"].lower()
    assert chart_render.RULE.lower() == color["rule"].lower()
    assert chart_render.MUTED.lower() == color["muted"].lower()


def test_templates_consume_the_shared_type_scale():
    report = REPORT.read_text(encoding="utf-8")
    deck = DECK.read_text(encoding="utf-8")
    for var in ("--h1-pt", "--cover-title-pt", "--cover-lede-pt",
                "--table-pt", "--caption-pt", "--label-pt"):
        assert f"var({var}" in report, f"report template does not consume {var}"
    for var in ("--deck-title-pt", "--deck-label-pt"):
        assert f"var({var}" in deck, f"deck template does not consume {var}"


def test_deck_contact_is_template_owned_in_the_assembler():
    import inspect
    import check_deck
    assert PUBLISHER in inspect.getsource(check_deck._cover_slide)
