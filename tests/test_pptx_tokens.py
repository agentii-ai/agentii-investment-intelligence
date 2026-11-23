"""Design tokens v1.2.0, roles and the 4/3 mapping (FR-150–FR-157)."""
from __future__ import annotations

import pytest

from office import pptx_tokens
from office.paths import UsageError

pytestmark = pytest.mark.office


def test_token_version_and_schema():
    tokens = pptx_tokens.load_tokens()
    assert tokens["version"] == "1.2.0"
    assert tokens["pptx"]["scale"] == pytest.approx(1.333333)
    assert tokens["pptx"]["width_pt"] == 960


def test_every_role_resolves():
    tokens = pptx_tokens.load_tokens()
    for role in tokens["deck"]["roles"]:
        assert pptx_tokens.role_pt(tokens, role) > 0
    for role in tokens["deck"]["spacing"]:
        assert pptx_tokens.deck_spacing(tokens, role) >= 0
    for role in tokens["color"]:
        assert pptx_tokens.color(tokens, role).startswith("#")


def test_four_thirds_mapping():
    tokens = pptx_tokens.load_tokens()
    assert pptx_tokens.pt_to_emu(1) == 12700
    assert pptx_tokens.slide_size(tokens) == (960 * 12700, 540 * 12700)
    assert pptx_tokens.scaled_pt(tokens, 720) == pytest.approx(960, abs=0.01)
    assert pptx_tokens.pt_to_in(72) == 1.0


def test_undefined_role_fails():
    tokens = pptx_tokens.load_tokens()
    with pytest.raises(UsageError, match="undeclared token"):
        pptx_tokens.role_pt(tokens, "nope_pt")
    with pytest.raises(UsageError, match="undeclared token"):
        pptx_tokens.color(tokens, "chartreuse")


def test_usage_validation():
    tokens = pptx_tokens.load_tokens()
    issues = pptx_tokens.validate_usage(
        tokens,
        fonts=["Georgia", "Comic Sans"],
        colors=["#dcaf3e", "#123456"],
        sizes=[22, 99],
    )
    assert any("Comic Sans" in issue for issue in issues)
    assert any("#123456" in issue for issue in issues)
    assert any("99" in issue for issue in issues)
    assert not any("Georgia" in issue for issue in issues)


def test_theme_hash_is_deterministic():
    tokens = pptx_tokens.load_tokens()
    assert pptx_tokens.token_hash(tokens) == pptx_tokens.token_hash(pptx_tokens.load_tokens())
    assert pptx_tokens.token_hash(tokens).startswith("sha256:")


def test_firm_mode_loads_its_own_tokens():
    firm = pptx_tokens.load_tokens(mode="firm-brand")
    assert firm["version"] == "1.2.0"
    default = pptx_tokens.load_tokens()
    assert firm["color"]["primary"] != default["color"]["primary"]
