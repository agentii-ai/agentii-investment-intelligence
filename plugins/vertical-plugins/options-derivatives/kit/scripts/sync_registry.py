#!/usr/bin/env python3
"""Bootstrap / refresh skill-registry.yaml from on-disk skills (spec 039 A1, FR-008/FR-009).

Walks plugins/vertical-plugins/*/skills/*/SKILL.md (flat layout, FR-E08(a)), parses frontmatter
(same convention as check.py), and emits one registry entry per skill. Existing
quality scores + enrichment history are PRESERVED across re-syncs (only structural
fields are refreshed from disk).

Invoked by sync-registry.sh. Derivations:
- vertical: from the on-disk path (plugins/vertical-plugins/<vertical>/...)
- retrieval_scope: from frontmatter (present on all current skills)
- layer_tags: inferred from retrieval_scope when no explicit frontmatter (see LAYER_BY_SCOPE);
  defaults to [L2]. Explicit frontmatter layer_tags/category_tags win when present.
- has_knowledge_frameworks: references/knowledge-frameworks.md existence
- spec_037_references: count of citation_id-bearing rows in that file (0 if absent)
- enrichment_axes: seeded per-vertical (see VERTICAL_AXES) on first sync, then
  PRESERVED verbatim — sectors_focus / analogue_tags are curator-authored (FR-008).
"""
from __future__ import annotations

import copy
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _registry  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGINS = REPO_ROOT / "plugins"

# Layer inference when a skill has no explicit layer_tags frontmatter.
# L1 structured lookups, L2 document analysis, L4 technical setups.
LAYER_BY_SCOPE = {
    "structured_only": ["L1"],
    "simple_lookup": ["L1"],
    "single_document": ["L2"],
    "unstructured_document_search": ["L2"],
}
# --- enrichment_axes seeding (FR-008; spec 039 Session 2026-07-19 Q5/Q8) ------
# enhance-skill.py queries spec-037 by these axes, NOT by layer_tags (FR-020).
# `domains` uses the spec-037 domain enum {fundamental, macro, event-driven, hybrid};
# `instrument_scope` defaults to ['equity'] and widens only where the spec says so.
# `sectors_focus` + `analogue_tags` start empty — they are curator-authored and are
# never overwritten by a re-sync.
DEFAULT_INSTRUMENT_SCOPE = ["equity"]
VERTICAL_AXES = {
    "macro-strategy":        {"domains": ["macro"]},
    "equity-research-core":  {"domains": ["fundamental"]},
    "industry-analysis":     {"domains": ["fundamental"]},
    "business-intelligence": {"domains": ["fundamental"]},
    "models-and-pitches":    {"domains": ["fundamental"]},
    "quantitative-analysis": {"domains": ["fundamental"]},
    "idea-generation":       {"domains": ["fundamental", "event-driven"]},
    "risk-and-psychology":   {"domains": ["fundamental"]},
    "trading-as-business":   {"domains": ["fundamental"]},
    "technical-analysis":    {"domains": ["hybrid"]},
    # instrument_scope widened per spec clarification (Session 2026-07-19, Q8)
    "options-derivatives":   {"domains": ["hybrid"], "instrument_scope": ["equity", "option"]},
    "portfolio-strategy":    {"domains": ["fundamental"],
                              "instrument_scope": ["equity", "option", "etf"]},
}

# --- spec 046 declarative-field derivation (Q12/Q25/Q41/Q45/Q53/Q60/Q79) ------
# All fields below land OPTIONAL (M-a) and are promoted per the §2.0 ladder; the
# schema change and this file are an atomic pair (Q12: a stale registry is a
# silently failing enforcement surface).
#
# Q45 deterministic default rule (verified R1 vertical counts):
#   technical-analysis + options-derivatives → early (9 skills)
#   macro-strategy → none (except macro-regime → early via explicit override)
#   everything else → late when get_realtime_quote is in allowed_tools, else none
_EARLY_VERTICALS = {"technical-analysis", "options-derivatives"}
_NONE_VERTICALS = {"macro-strategy"}
# Q60 freshness windows by skill type (days); frontmatter override wins.
_FRESHNESS_BY_VERTICAL = {
    # price-sensitive (1d)
    "technical-analysis": 1, "options-derivatives": 1,
    # earnings-driven (7d)
    "equity-research-core": 7, "quantitative-analysis": 7, "business-intelligence": 7,
    "industry-analysis": 7, "models-and-pitches": 7, "idea-generation": 7, "bio-pharm": 7,
    # structural (30d)
    "macro-strategy": 30, "portfolio-strategy": 30, "risk-and-psychology": 30,
    "trading-as-business": 30,
}


def derive_market_data_stage(vertical: str, meta: dict) -> str:
    """Q45: explicit frontmatter override wins; otherwise the vertical default."""
    override = meta.get("market_data_stage")
    if override in ("early", "late", "none"):
        return override
    if vertical in _EARLY_VERTICALS:
        return "early"
    if vertical in _NONE_VERTICALS:
        return "none"
    tools = meta.get("allowed_tools") or []
    return "late" if "get_realtime_quote" in tools else "none"


def derive_sectors_focus(sectors: list[str]) -> list[str]:
    """Q53: dotted taxonomy paths → boost terms. leaf segments after the top-level
    sector, underscores → spaces. Empty/absent → caller preserves the curator value."""
    terms: list[str] = []
    for path in sectors or []:
        parts = path.split(".")
        for seg in parts[1:]:
            term = seg.replace("_", " ")
            if term and term not in terms:
                terms.append(term)
    return terms


def derive_modes(skill_dir: Path, meta: dict, vertical: str) -> list[dict]:
    """Q79/M0: canonical mode location = references/modes.md '### Mode: <slug>' headings.
    Skills without that file expose exactly one implicit mode, `default`.
    M2 (Q79/Q41): each mode carries its own `market_data_stage` — the Q45
    deterministic default applied at mode granularity (the skill-level stage,
    since vertical defaults are mode-uniform; per-mode overrides land later)."""
    modes_file = skill_dir / "references" / "modes.md"
    modes: list[dict] = []
    if modes_file.is_file():
        text = modes_file.read_text(encoding="utf-8")
        # Real-world heading: "### Mode: <slug> (<meta>)" — e.g. an anchor like
        # "(1_1 — anchor)". Tolerate the optional trailing parenthetical.
        for m in re.finditer(r"^### Mode:\s*([a-z0-9][a-z0-9-]*)\s*(?:\(.*\))?\s*$", text,
                             flags=re.MULTILINE):
            slug = m.group(1)
            if slug != "all" and slug not in [x["slug"] for x in modes]:
                modes.append({"slug": slug,
                              "market_data_stage": derive_market_data_stage(vertical, meta)})
    if not modes:
        modes.append({"slug": "default", "title": "Default (implicit — no references/modes.md)",
                      "market_data_stage": derive_market_data_stage(vertical, meta)})
    return modes


def default_axes(vertical: str) -> dict:
    """Seed enrichment_axes for a vertical. Returns a fresh, unshared structure so
    the emitted YAML never aliases one skill's axes onto another's."""
    seed = VERTICAL_AXES.get(vertical, {})
    return {
        "sectors_focus": [],
        "domains": list(seed.get("domains", ["fundamental"])),
        "instrument_scope": list(seed.get("instrument_scope", DEFAULT_INSTRUMENT_SCOPE)),
        "analogue_tags": {
            "market_regime": [],
            "event_type": [],
            "company_situation": [],
        },
    }


# /v/ citation links carry a citation_id path segment; count rows that reference one.
_CITATION_RE = re.compile(r"/v/[^/\s)]+/[A-Za-z0-9_-]+/")


def _parse_frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    try:
        _, fm, _ = text.split("---", 2)
        return yaml.safe_load(fm) or {}
    except (ValueError, yaml.YAMLError):
        return {}


def _count_spec037_refs(skill_dir: Path) -> int:
    kf = skill_dir / "references" / "knowledge-frameworks.md"
    if not kf.is_file():
        return 0
    return len(set(_CITATION_RE.findall(kf.read_text(encoding="utf-8"))))


def build_entries() -> list[dict]:
    entries = []
    for sk in sorted(PLUGINS.glob("vertical-plugins/*/skills/*/SKILL.md")):
        skill_dir = sk.parent
        # path: plugins/vertical-plugins/<vertical>/skills/<name>/SKILL.md
        vertical = sk.relative_to(PLUGINS / "vertical-plugins").parts[0]
        meta = _parse_frontmatter(sk.read_text(encoding="utf-8"))
        name = meta.get("name", skill_dir.name)
        scope = meta.get("retrieval_scope")
        # list(...) is load-bearing: LAYER_BY_SCOPE returns a shared list object, and
        # emitting it for N skills would produce YAML anchors/aliases (&id001/*id001),
        # so an in-memory edit to one entry would mutate every aliased entry.
        layer_tags = list(meta.get("layer_tags") or LAYER_BY_SCOPE.get(scope, ["L2"]))
        kf_exists = (skill_dir / "references" / "knowledge-frameworks.md").is_file()
        sectors = list(meta.get("sectors") or [])
        entries.append(
            {
                "skill_name": name,
                "vertical": vertical,
                "layer_tags": layer_tags,
                "category_tags": list(meta.get("category_tags") or []),
                "retrieval_scope": scope,
                "enrichment_axes": default_axes(vertical),
                "has_knowledge_frameworks": kf_exists,
                "spec_037_references": _count_spec037_refs(skill_dir),
                # --- spec 046 fields (all optional at this stage, M-a) ---
                # T157 (Q12/Q105). `requires` distinguishes THREE states, and the
                # first version collapsed two of them:
                #
                #   ["xbrl_coverage: fresh"]  preconditions declared
                #   []                        DECLARED none — a decision
                #   None                      NOT YET DECIDED
                #
                # The old `list(meta.get("requires") or [])` turned the third into
                # the second, so an undecided skill was indistinguishable from one
                # that had deliberately examined its preconditions and found none.
                # It also made the schema's `required: [... "requires" ...]` clause
                # meaningless: jsonschema checks key PRESENCE, so 80 auto-generated
                # empty lists satisfied it while the gate stayed inert. Presence is
                # not content — the same distinction Q145 had to make about modes.
                "requires": (None if meta.get("requires") is None
                             else list(meta.get("requires"))),
                "role": meta.get("role", "analysis"),
                # Spec 072 T003/T077: `report` is the primary name and
                # `synthesize` is its deprecated alias for one release.
                "aliases": list(meta.get("aliases") or []),
                "modes": derive_modes(skill_dir, meta, vertical),
                "essentials_modes": list(meta.get("essentials_modes") or []),
                "sectors": sectors,
                "freshness_window": int(meta["freshness_window"]) if meta.get("freshness_window") is not None
                else _FRESHNESS_BY_VERTICAL.get(vertical, 7),
                "market_data_stage": derive_market_data_stage(vertical, meta),
            }
        )
    return entries


def sync(path: Path | None = None) -> int:
    target = path or _registry.DEFAULT_REGISTRY_PATH
    prev = {s.get("skill_name"): s for s in _registry.load_registry(target).get("skills", [])}
    entries = build_entries()
    for e in entries:
        old = prev.get(e["skill_name"], {})
        # Preserve enrichment/scoring history; refresh structural fields from disk.
        e["quality_score"] = old.get("quality_score")
        e["quality_score_prev"] = old.get("quality_score_prev")
        e["last_enriched"] = old.get("last_enriched")
        e["enrichment_workflows_applied"] = copy.deepcopy(
            old.get("enrichment_workflows_applied", [])
        )
        # enrichment_axes is curator-authored (FR-008): once present, never clobbered
        # by a re-sync. Missing sub-keys are backfilled from the vertical seed so a
        # schema addition never leaves an entry half-populated.
        if old.get("enrichment_axes"):
            merged = e["enrichment_axes"]
            merged.update(copy.deepcopy(old["enrichment_axes"]))
            tags = merged.setdefault("analogue_tags", {})
            for axis in ("market_regime", "event_type", "company_situation"):
                tags.setdefault(axis, [])
            # Q53: a declared `sectors` frontmatter derives sectors_focus (boost
            # terms from the dotted paths); an empty declaration means the curator
            # owns it — never clobbered by a re-sync.
            if e.get("sectors"):
                merged["sectors_focus"] = derive_sectors_focus(e["sectors"])
            e["enrichment_axes"] = merged
    doc = {
        "version": "1.0.0",
        "generated_by": "scripts/sync-registry.sh",
        "skills": entries,
    }
    _registry.save_registry(doc, target)
    return len(entries)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Bootstrap/refresh skill-registry.yaml")
    p.add_argument("--report-missing", action="store_true",
                   help="list skills whose only mode is the implicit 'default' (no references/modes.md)")
    args = p.parse_args()

    n = sync()
    if args.report_missing:
        entries = _registry.load_registry().get("skills", [])
        missing = [s["skill_name"] for s in entries
                   if [m["slug"] for m in s.get("modes", [])] == ["default"]]
        print(f"{len(missing)} skills with only the implicit 'default' mode:")
        for name in missing:
            print(f"  - {name}")
    print(f"OK — skill-registry.yaml written with {n} entries.")
