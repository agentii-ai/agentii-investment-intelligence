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


@pytest.mark.parametrize("name", FEATURE_DOCS)
def test_required_design_artifact_is_present(name):
    path = SPEC_CONTRACTS.parent / name
    assert path.is_file(), f"{name} is missing from the feature directory"
    assert path.read_text(encoding="utf-8").strip()
