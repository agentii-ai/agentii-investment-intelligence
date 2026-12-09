"""The six 073 schemas are valid Draft 2020-12 and match the spec copies byte-for-byte."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import jsonschema
import pytest

KIT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = KIT_ROOT.parent
SPEC_CONTRACTS = REPO_ROOT / "specs" / "073-financial-xlsx-pptx" / "contracts"
KIT_CONTRACTS = KIT_ROOT / "contracts"

SCHEMAS = (
    "workbook-spec.schema.json",
    "deck-spec.schema.json",
    "office-manifest.schema.json",
    "design-tokens.schema.json",
    "vertical-profile.schema.json",
    "benchmark.schema.json",
)

pytestmark = pytest.mark.office


@pytest.mark.parametrize("name", SCHEMAS)
def test_schema_valid_draft_2020_12(name):
    payload = json.loads((SPEC_CONTRACTS / name).read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(payload)
    assert payload["$schema"] == "https://json-schema.org/draft/2020-12/schema"


@pytest.mark.parametrize("name", SCHEMAS)
def test_kit_copy_matches_spec(name):
    spec_bytes = (SPEC_CONTRACTS / name).read_bytes()
    kit_bytes = (KIT_CONTRACTS / name).read_bytes()
    assert kit_bytes == spec_bytes, f"{name} diverged from the spec contract"


@pytest.mark.parametrize("name", SCHEMAS)
def test_schema_rejects_unknown_properties(name):
    schema = json.loads((SPEC_CONTRACTS / name).read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    errors = list(validator.iter_errors({"unexpected": True}))
    assert errors, f"{name} accepted an empty/unknown document"


FEATURE_DOCS = ("research.md", "data-model.md", "quickstart.md")


# ---------------------------------------------------------------------------
# deck-spec v2.1 — pitch-deck archetype contract (T240)

def _deck_schema() -> dict:
    return json.loads((SPEC_CONTRACTS / "deck-spec.schema.json").read_text(encoding="utf-8"))


def _minimal_deck(*, version: str = "2.1", deck_type: str = "pitch-deck", pitch: bool = True) -> dict:
    def content(index: int, title: str, extra: dict | None = None) -> dict:
        slide = {
            "slide_index": index,
            "kind": "content",
            "layout_name": "content",
            "title": title,
            "message": f"{title} message",
            "section": "case",
            "exhibit_ref": f"ex-{index}",
            "binding_refs": ["b1"],
            "source_footer": "Source: model",
            "trace_refs": ["Sheet!A1"],
        }
        slide.update(extra or {})
        return slide

    slides = [
        {"slide_index": 1, "kind": "cover", "layout_name": "title", "title": "Cover",
         "message": "Cover", "exemption": "cover"},
        content(2, "Thesis", {"archetype": "title_thesis"} if pitch else None),
        content(3, "Ask", {
            "archetype": "returns_ask",
            "ask": {"target_price": 10.0, "upside_pct": 20.0, "horizon": "medium", "action": "buy"},
        } if pitch else None),
        content(4, "Risk", {"archetype": "risk_rebuttal"} if pitch else None),
        {"slide_index": 5, "kind": "disclaimer", "layout_name": "disclaimer",
         "title": "Disclaimer", "message": "Important information", "exemption": "disclaimer"},
    ]
    deck = {
        "spec_version": version,
        "deck_type": deck_type,
        "title": "Test deck",
        "template": {"id": "house-pitch-deck", "version": "1.0.1"},
        "theme_mode": "default",
        "design_token_version": "1.2.0",
        "slide_size": {"width_in": 13.333, "height_in": 7.5, "width_pt": 960,
                       "height_pt": 540, "scale": 1.333333},
        "slide_layouts": {name: {"master": "master"}
                          for name in ("title", "content", "section", "appendix", "disclaimer")},
        "sections": [{"id": "case", "conclusion": "The case is strong and fully evidenced."}],
        "slides": slides,
        "bindings": [],
        "source_footers": [],
        "speaker_notes": [],
    }
    if pitch:
        deck["slide_budget"] = {"minutes": 10, "min_slides": 8, "max_slides": 12}
    return deck


def test_deck_v21_pitch_valid():
    validator = jsonschema.Draft202012Validator(_deck_schema())
    assert validator.is_valid(_minimal_deck())


def test_pitch_content_slide_requires_archetype():
    validator = jsonschema.Draft202012Validator(_deck_schema())
    deck = _minimal_deck()
    deck["slides"][1].pop("archetype")
    assert not validator.is_valid(deck)


def test_pitch_bookend_must_not_carry_archetype():
    validator = jsonschema.Draft202012Validator(_deck_schema())
    deck = _minimal_deck()
    deck["slides"][0]["archetype"] = "other"
    assert not validator.is_valid(deck)


def test_pitch_requires_slide_budget():
    validator = jsonschema.Draft202012Validator(_deck_schema())
    deck = _minimal_deck()
    deck.pop("slide_budget")
    assert not validator.is_valid(deck)


def test_pitch_returns_ask_requires_ask():
    validator = jsonschema.Draft202012Validator(_deck_schema())
    deck = _minimal_deck()
    deck["slides"][2].pop("ask")
    assert not validator.is_valid(deck)


def test_pitch_catalyst_requires_content_blocks():
    validator = jsonschema.Draft202012Validator(_deck_schema())
    deck = _minimal_deck()
    deck["slides"][1]["archetype"] = "catalyst"
    assert not validator.is_valid(deck)
    deck["slides"][1]["content_blocks"] = [
        {"type": "timeline", "observable_event": "NRC decision", "horizon": "medium"}
    ]
    assert validator.is_valid(deck)


def test_deck_v20_remains_valid():
    validator = jsonschema.Draft202012Validator(_deck_schema())
    assert validator.is_valid(_minimal_deck(version="2.0", deck_type="valuation-deck", pitch=False))


def test_deck_v20_pitch_remains_readable():
    validator = jsonschema.Draft202012Validator(_deck_schema())
    assert validator.is_valid(_minimal_deck(version="2.0", deck_type="pitch-deck", pitch=False))


def test_deck_schema_declares_v21_fields():
    schema = _deck_schema()
    slide_props = schema["properties"]["slides"]["items"]["properties"]
    assert {"archetype", "content_blocks", "ask"} <= set(slide_props)
    assert {"slide_budget", "pitch_rubric"} <= set(schema["properties"])
    assert "2.1" in schema["properties"]["spec_version"]["enum"]


def test_gate_catalogue_lists_pitch_gates():
    text = (KIT_CONTRACTS / "office-gates.md").read_text(encoding="utf-8")
    for gate in ("pitch-skeleton", "pitch-argument", "pitch-rubric"):
        assert gate in text


def test_benchmark_schema_accepts_pitch_deck_kind():
    schema = json.loads((SPEC_CONTRACTS / "benchmark.schema.json").read_text(encoding="utf-8"))
    assert "pitch_deck" in schema["$defs"]["Task"]["properties"]["kind"]["enum"]


@pytest.mark.parametrize("name", FEATURE_DOCS)
def test_required_design_artifact_is_present(name):
    path = SPEC_CONTRACTS.parent / name
    assert path.is_file(), f"{name} is missing from the feature directory"
    assert path.read_text(encoding="utf-8").strip()
