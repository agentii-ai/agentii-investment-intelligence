"""Template registry: registration, resolution, refusal and planned templates."""
from __future__ import annotations

import pytest

from office.paths import UsageError
from office.template_registry import TemplateEntry, TemplateRegistry, TemplateProfile

pytestmark = pytest.mark.office


def _entry(tid="t1", version="1.0.0", kind="xlsx", status="active") -> TemplateEntry:
    return TemplateEntry(
        id=tid,
        version=version,
        kind=kind,
        owner="agentii",
        vertical="models-and-pitches",
        tokens_version="1.2.0",
        path=f"templates/office/models/{tid}.xlsx",
        gates=["manifest"],
        status=status,
    )


def test_register_list_resolve():
    registry = TemplateRegistry([_entry(), _entry(version="1.1.0")])
    assert len(registry.list()) == 2
    assert registry.resolve("t1", "1.0.0").version == "1.0.0"
    assert registry.resolve("t1").version == "1.1.0"


def test_duplicate_registration_rejected():
    registry = TemplateRegistry([_entry()])
    with pytest.raises(UsageError, match="duplicate"):
        registry.register(_entry())


def test_unknown_template_refused():
    registry = TemplateRegistry([_entry()])
    with pytest.raises(UsageError, match="unregistered"):
        registry.resolve("missing")


def test_planned_template_not_resolvable():
    registry = TemplateRegistry([_entry(status="planned")])
    with pytest.raises(UsageError, match="planned"):
        registry.resolve("t1")


def test_refused_template_not_resolvable():
    registry = TemplateRegistry([_entry()])
    registry.refuse("t1", "1.0.0", "licence review failed")
    with pytest.raises(UsageError, match="refused"):
        registry.resolve("t1")


def test_house_fallback_is_recorded():
    registry = TemplateRegistry([_entry("house-3statement")])
    entry, substituted = registry.resolve_or_house("missing", None, "xlsx")
    assert entry.id == "house-3statement"
    assert substituted is True


def test_real_registry_has_house_and_planned_entries():
    registry = TemplateRegistry.load()
    ids = {entry.id for entry in registry.list()}
    for required in (
        "house-3statement",
        "house-dcf",
        "house-comps",
        "house-lbo",
        "house-research-deck",
        "house-pitch-deck",
    ):
        assert required in ids
    planned = [entry for entry in registry.list() if entry.status == "planned"]
    assert planned and all(not entry.status == "active" for entry in planned)
    assert all(entry.tokens_version == "1.2.0" for entry in registry.list())


def test_active_templates_have_files_and_planned_ones_stay_planned():
    from office.paths import kit_root

    registry = TemplateRegistry.load()
    for entry in registry.list():
        path = kit_root() / entry.path
        if entry.status == "active":
            assert path.is_file(), f"active template has no file: {entry.id} ({entry.path})"
        elif entry.status == "planned":
            with pytest.raises(UsageError, match="planned"):
                registry.resolve(entry.id, entry.version)


def test_template_profile_placeholder():
    profile = TemplateProfile(
        template_id="house-research-deck",
        version="1.0.0",
        kind="pptx",
        theme_fonts={"headline": "Georgia", "body": "Arial"},
        palette=["#dcaf3e", "#1e2a4a", "#f0ede3"],
        layouts=["title", "content", "divider"],
    )
    payload = profile.to_dict()
    assert payload["theme_fonts"]["headline"] == "Georgia"
    assert payload["palette"][0] == "#dcaf3e"
