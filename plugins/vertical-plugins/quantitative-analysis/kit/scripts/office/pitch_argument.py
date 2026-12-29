"""Pitch-deck grammar: archetypes, sequence, budget, argument gates and rubric.

Implements FR-078 (normative skeleton and duration budget), FR-081 (twelve
archetypes and per-archetype contracts) and FR-082 (structural argument gates
with rubric-scored judgment). The module is pure: it reads a deck-spec mapping
and returns findings; the gate wrappers live in ``office_gates`` and the build
and check paths wire them in.

A v2.0 pitch deck is legacy-readable: callers should skip these gates for
``spec_version == "2.0"`` and record a pre-v2.1 warning instead (the plan's
backward-compatibility rule).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

ARCHETYPES = (
    "title_thesis",
    "company_snapshot",
    "industry_context",
    "business_overview",
    "pillar",
    "catalyst",
    "valuation",
    "financials",
    "risk_rebuttal",
    "returns_ask",
    "comparison",
    "other",
)

BOOKEND_KINDS = ("cover", "divider", "appendix", "disclaimer")

# Ordered groups. "valuation" and "financials" share a slot, so either order is
# accepted within that step of the funnel.
SEQUENCE_GROUPS: tuple[tuple[str, ...], ...] = (
    ("title_thesis",),
    ("company_snapshot",),
    ("industry_context",),
    ("business_overview",),
    ("pillar",),
    ("catalyst",),
    ("valuation", "financials"),
    ("comparison",),
    ("risk_rebuttal",),
    ("returns_ask",),
)
REQUIRED_GROUPS = (0, 1, 4, 5, 6, 8, 9)
OPTIONAL_GROUPS = (2, 3, 7)
# Normative optional pages (FR-078). All other archetypes are required.
OPTIONAL_ARCHETYPES = ("industry_context", "business_overview", "comparison")
# Archetypes that appear at most once in a pitch deck.
SINGULAR_ARCHETYPES = ("title_thesis", "company_snapshot", "risk_rebuttal", "returns_ask")

PILLAR_MIN, PILLAR_MAX = 3, 6
CATALYST_MIN, CATALYST_MAX = 1, 3
RISK_MIN, RISK_MAX = 1, 2
DEFAULT_FLOOR = 3.0
# The corpus blueprint caps a pitch page title at 12 words (05_deck_blueprint);
# the generic 072 grammar allows 20 for other deck types.
TITLE_MAX_WORDS = 12
# Required for a "scored" rubric; falsification is the corpus's separate
# dimension and is recorded when supplied without being required.
RUBRIC_DIMENSIONS = (
    "thesis_clarity",
    "evidence_quality",
    "catalyst_specificity",
    "valuation_rigor",
    "risk_handling",
)
OPTIONAL_RUBRIC_DIMENSIONS = ("falsification",)
ALL_RUBRIC_DIMENSIONS = RUBRIC_DIMENSIONS + OPTIONAL_RUBRIC_DIMENSIONS

_GROUP_OF = {
    archetype: index
    for index, group in enumerate(SEQUENCE_GROUPS)
    for archetype in group
}


@dataclass
class SkeletonReport:
    issues: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)


def content_slides(spec: Mapping) -> list[Mapping]:
    slides = [slide for slide in spec.get("slides") or [] if slide.get("kind") == "content"]
    return sorted(slides, key=lambda slide: slide.get("slide_index", 0))


def _tables(spec: Mapping) -> dict[str, Mapping]:
    return {table.get("id"): table for table in spec.get("tables") or []}


def _slide_table_ids(slide: Mapping) -> list[str]:
    """Table ids declared either directly or through a content block."""
    ids = list(slide.get("table_ids") or [])
    ids.extend(
        block.get("ref")
        for block in slide.get("content_blocks") or []
        if block.get("type") == "table" and block.get("ref")
    )
    return list(dict.fromkeys(str(item) for item in ids if item))


def _slide_citations(spec: Mapping, slide: Mapping) -> list[str]:
    citations: list[str] = []
    if slide.get("source_footer"):
        citations.append(str(slide["source_footer"]))
    for footer in spec.get("source_footers") or []:
        if footer.get("slide_index") == slide.get("slide_index") and footer.get("citation"):
            citations.append(str(footer["citation"]))
    return citations


def pillar_evidence_issues(spec: Mapping) -> list[str]:
    """A pillar's evidence refs must resolve to its source or a declared object.

    The corpus's blocking rule is "each pillar bound to at least one evidence
    reference"; a non-empty string alone is not a bound reference. A ref resolves
    when it is exactly a declared binding/table/chart id, or exactly a citation
    declared for that slide (source footer, source_footers, or evidence list).
    Prefix matching is deliberately not accepted: a fabricated claim can share a
    source's prefix.
    """
    issues: list[str] = []
    if spec.get("deck_type") != "pitch-deck":
        return issues
    declared = {
        str(item.get("id", "")).casefold()
        for group in (spec.get("bindings") or [], spec.get("tables") or [], spec.get("charts") or [])
        for item in group
        if item.get("id")
    }
    for slide in content_slides(spec):
        if slide.get("archetype") != "pillar":
            continue
        refs = slide.get("evidence_refs") or []
        if not refs:
            issues.append(
                f"pitch-argument: pillar slide {slide.get('slide_index')} has no evidence reference"
            )
            continue
        citations = {
            citation.strip().casefold()
            for citation in _slide_citations(spec, slide)
            if citation.strip()
        }
        for ref in refs:
            text = str(ref).strip().casefold()
            if not text:
                issues.append(
                    f"pitch-argument: pillar slide {slide.get('slide_index')} has an empty evidence reference"
                )
                continue
            if text in declared or text in citations:
                continue
            issues.append(
                f"pitch-argument: pillar slide {slide.get('slide_index')} evidence {ref!r} "
                "does not resolve to its source citation"
            )
    return issues


def expected_bounds(minutes: float) -> tuple[int, int]:
    """Duration-scaled budget bounds (8–12 slides per ten minutes)."""
    if not minutes or minutes <= 0:
        return 1, 1
    return max(1, round(0.8 * minutes)), max(1, round(1.2 * minutes))


def pitch_skeleton_report(spec: Mapping) -> SkeletonReport:
    """Archetype presence, bookend exemption, normative order and slide budget."""
    report = SkeletonReport()
    if spec.get("deck_type") != "pitch-deck":
        report.evidence = {"applicable": False}
        return report

    slides = sorted(spec.get("slides") or [], key=lambda slide: slide.get("slide_index", 0))
    content = content_slides(spec)
    budget = spec.get("slide_budget") or {}
    counted = [slide for slide in slides if slide.get("kind") not in ("appendix", "disclaimer")]

    for slide in content:
        if not slide.get("archetype"):
            report.issues.append(
                f"pitch-skeleton: slide {slide.get('slide_index')} has no archetype"
            )
        elif slide["archetype"] not in ARCHETYPES:
            report.issues.append(
                f"pitch-skeleton: slide {slide.get('slide_index')} has unknown archetype {slide['archetype']}"
            )
        words = len(str(slide.get("title") or "").split())
        if words > TITLE_MAX_WORDS:
            report.issues.append(
                f"pitch-skeleton: slide {slide.get('slide_index')} title is {words} words; "
                f"pitch-deck titles must be <= {TITLE_MAX_WORDS} words"
            )
    for slide in slides:
        if slide.get("kind") in BOOKEND_KINDS and slide.get("archetype"):
            report.issues.append(
                f"pitch-skeleton: {slide.get('kind')} slide {slide.get('slide_index')} must not carry an archetype"
            )
        if slide.get("kind") == "executive_summary":
            report.issues.append(
                f"pitch-skeleton: executive_summary slide {slide.get('slide_index')} is not part of the pitch grammar; use title_thesis"
            )

    last_group = -1
    for slide in content:
        archetype = slide.get("archetype")
        if not archetype or archetype not in _GROUP_OF:
            continue
        group = _GROUP_OF[archetype]
        if group < last_group:
            report.issues.append(
                f"pitch-skeleton: slide {slide.get('slide_index')} ({archetype}) is out of the normative order"
            )
        else:
            last_group = group

    seen_groups = {_GROUP_OF[slide["archetype"]] for slide in content if slide.get("archetype") in _GROUP_OF}
    for group in REQUIRED_GROUPS:
        if group not in seen_groups:
            names = "/".join(SEQUENCE_GROUPS[group])
            report.issues.append(f"pitch-skeleton: required {names} page is missing")

    pillars = sum(1 for slide in content if slide.get("archetype") == "pillar")
    if not PILLAR_MIN <= pillars <= PILLAR_MAX:
        report.issues.append(
            f"pitch-skeleton: {pillars} pillar pages; the deck requires {PILLAR_MIN}-{PILLAR_MAX}"
        )
    catalysts = sum(1 for slide in content if slide.get("archetype") == "catalyst")
    if not CATALYST_MIN <= catalysts <= CATALYST_MAX:
        report.issues.append(
            f"pitch-skeleton: {catalysts} catalyst pages; the deck requires {CATALYST_MIN}-{CATALYST_MAX}"
        )

    if not budget:
        report.issues.append("pitch-skeleton: pitch deck has no slide_budget")
    else:
        minutes = budget.get("minutes")
        minimum = budget.get("min_slides")
        maximum = budget.get("max_slides")
        if minimum is None or maximum is None or minimum > maximum:
            report.issues.append("pitch-skeleton: slide_budget min/max are invalid")
        else:
            expected_min, expected_max = expected_bounds(float(minutes or 0))
            if minimum < expected_min or maximum > expected_max:
                report.issues.append(
                    f"pitch-skeleton: {minutes}-minute budget {minimum}-{maximum} exceeds {expected_min}-{expected_max}"
                )
            if not minimum <= len(counted) <= maximum:
                report.issues.append(
                    f"pitch-skeleton: {len(counted)} counted slides fall outside the declared {minimum}-{maximum}"
                )

    report.evidence = {
        "content_slides": len(content),
        "counted_slides": len(counted),
        "pillars": pillars,
        "catalysts": catalysts,
        "other_pages": sum(1 for slide in content if slide.get("archetype") == "other"),
        "budget": budget,
    }
    return report


RISK_HEADER_TOKENS = ("risk", "concern", "objection", "challenge", "issue", "bear", "worry")
REBUTTAL_HEADER_TOKENS = (
    "rebuttal",
    "response",
    "mitigant",
    "mitigation",
    "answer",
    "offset",
    "why",
)


def _risk_form_issue(slide: Mapping, tables: Mapping[str, Mapping]) -> str | None:
    """A risk page must be a two-column concession/rebuttal table with 1–2 risks."""
    index = slide.get("slide_index")
    table_ids = _slide_table_ids(slide)
    if len(table_ids) != 1:
        return (
            f"pitch-argument: risk slide {index} must reference exactly one two-column "
            "concession-rebuttal table"
        )
    table = tables.get(str(table_ids[0]))
    if not table:
        return f"pitch-argument: risk slide {index} references an unknown table {table_ids[0]}"
    columns = [str(column).lower() for column in table.get("columns") or []]
    if len(columns) != 2:
        return f"pitch-argument: risk slide {index} must use exactly two columns"
    if not any(token in columns[0] for token in RISK_HEADER_TOKENS):
        return f"pitch-argument: risk slide {index} first column is not a risk/concern column"
    if not any(token in columns[1] for token in REBUTTAL_HEADER_TOKENS):
        return f"pitch-argument: risk slide {index} second column is not a rebuttal/mitigant column"
    rows = len(table.get("rows") or [])
    if not RISK_MIN <= rows <= RISK_MAX:
        return (
            f"pitch-argument: risk slide {index} has {rows} risks; "
            f"it requires {RISK_MIN}-{RISK_MAX}"
        )
    return None


def pitch_argument_issues(spec: Mapping) -> list[str]:
    """Blocking structural checks: pillars, catalysts, risk rebuttal and ask."""
    issues: list[str] = []
    if spec.get("deck_type") != "pitch-deck":
        return issues
    content = content_slides(spec)
    tables = _tables(spec)
    issues.extend(pillar_evidence_issues(spec))

    for archetype in SINGULAR_ARCHETYPES:
        count = sum(1 for slide in content if slide.get("archetype") == archetype)
        if count != 1:
            issues.append(f"pitch-argument: {count} {archetype} pages; exactly one is required")

    events = 0
    for slide in content:
        archetype = slide.get("archetype")
        index = slide.get("slide_index")
        if archetype == "catalyst":
            blocks = slide.get("content_blocks") or []
            if not blocks:
                issues.append(f"pitch-argument: catalyst slide {index} has no catalyst blocks")
            for block in blocks:
                if not block.get("observable_event"):
                    issues.append(
                        f"pitch-argument: catalyst slide {index} block has no observable event"
                    )
                if not block.get("horizon"):
                    issues.append(
                        f"pitch-argument: catalyst slide {index} block has no horizon"
                    )
                if block.get("observable_event") and block.get("horizon"):
                    events += 1
        if archetype == "risk_rebuttal":
            issue = _risk_form_issue(slide, tables)
            if issue:
                issues.append(issue)
        if archetype == "returns_ask":
            ask = slide.get("ask") or {}
            missing = [
                field
                for field in ("target_price", "upside_pct", "horizon", "action")
                if ask.get(field) is None
            ]
            if missing:
                issues.append(
                    f"pitch-argument: returns_ask slide {index} is missing {', '.join(missing)}"
                )

    if not CATALYST_MIN <= events <= CATALYST_MAX:
        issues.append(
            f"pitch-argument: {events} catalyst events; the deck requires {CATALYST_MIN}-{CATALYST_MAX}"
        )
    return issues


def pitch_contract_warnings(spec: Mapping) -> list[str]:
    """Advisory checks from the Sohn corpus's measured page contracts.

    These are never blocking: the spec treats judgment as rubric-scored. They
    tell the authoring skill where a page is below the corpus's declared form.
    """
    warnings: list[str] = []
    content = content_slides(spec)
    by_archetype: dict[str, list[Mapping]] = {}
    for slide in content:
        archetype = slide.get("archetype")
        if archetype:
            by_archetype.setdefault(archetype, []).append(slide)

    thesis = (by_archetype.get("title_thesis") or [None])[0]
    if thesis is not None and not str(thesis.get("consensus_contrast") or "").strip():
        warnings.append(
            "pitch-rubric: title_thesis has no consensus contrast; the corpus anchor "
            "scores a falsifiable thesis with a quantified consensus gap"
        )

    for slide in by_archetype.get("valuation", []):
        if not slide.get("valuation_method"):
            warnings.append(
                f"pitch-rubric: valuation slide {slide.get('slide_index')} declares no valuation_method "
                "(multiple/sotp/bridge/dcf/other)"
            )
        if not str(slide.get("assumptions") or "").strip():
            warnings.append(
                f"pitch-rubric: valuation slide {slide.get('slide_index')} has no assumptions footnote"
            )

    for slide in by_archetype.get("pillar", []):
        evidence = slide.get("evidence_refs") or []
        bullets = [
            block for block in slide.get("content_blocks") or []
            if block.get("type") == "bullets" and block.get("text")
        ]
        points = len(evidence) + len(bullets)
        if points < 3:
            warnings.append(
                f"pitch-rubric: pillar slide {slide.get('slide_index')} has {points} "
                "evidence point(s); the corpus form uses three"
            )

    catalyst_horizons = [
        block.get("horizon")
        for slide in by_archetype.get("catalyst", [])
        for block in slide.get("content_blocks") or []
        if block.get("observable_event") and block.get("horizon")
    ]
    if catalyst_horizons and not any(horizon in {"near", "medium"} for horizon in catalyst_horizons):
        warnings.append(
            "pitch-rubric: every catalyst is long-horizon; the corpus expects at least one "
            "near- or medium-horizon observable event"
        )

    for slide in by_archetype.get("financials", []):
        table_ids = _slide_table_ids(slide)
        tables = _tables(spec)
        columns = []
        if table_ids and str(table_ids[0]) in tables:
            columns = tables[str(table_ids[0])].get("columns") or []
        if columns and len(columns) < 6:  # label + 3 historical + 2 forecast
            warnings.append(
                f"pitch-rubric: financials slide {slide.get('slide_index')} has {len(columns)} "
                "columns; the corpus form is 3 historical + 2 forecast years with units"
            )

    for slide in by_archetype.get("company_snapshot", []):
        has_cards = any(
            block.get("type") == "kpi_cards" for block in slide.get("content_blocks") or []
        )
        if not _slide_table_ids(slide) and not has_cards:
            warnings.append(
                f"pitch-rubric: company_snapshot slide {slide.get('slide_index')} has no "
                "KPI cards or table to source the 2x3 metric grid"
            )

    other_pages = len(by_archetype.get("other", []))
    if other_pages:
        warnings.append(
            f"pitch-rubric: {other_pages} 'other' pages need a companion-summary justification"
        )
    return warnings


def pitch_rubric_report(spec: Mapping) -> dict:
    """Validate and record the authoring skill's judgment scores (advisory).

    ``scored`` requires every required dimension. A partial block is
    ``incomplete``; an empty block is ``not_run``. The optional ``falsification``
    dimension is recorded when supplied.
    """
    supplied = spec.get("pitch_rubric") or {}
    floor = supplied.get("floor", DEFAULT_FLOOR)
    dimensions = {
        dimension: supplied.get(dimension) for dimension in ALL_RUBRIC_DIMENSIONS
    }
    required_supplied = [
        dimension for dimension in RUBRIC_DIMENSIONS if dimensions.get(dimension) is not None
    ]
    optional_supplied = any(
        dimensions.get(dimension) is not None for dimension in OPTIONAL_RUBRIC_DIMENSIONS
    )
    if not required_supplied:
        status = "incomplete" if optional_supplied else "not_run"
    elif len(required_supplied) < len(RUBRIC_DIMENSIONS):
        status = "incomplete"
    else:
        status = "scored"
    below = [
        f"{dimension}={value}"
        for dimension, value in dimensions.items()
        if value is not None and value < floor
    ]
    below_floor_warnings = [
        f"pitch-rubric: {entry} is below the floor {floor}" for entry in below
    ]
    other_pages = sum(
        1 for slide in content_slides(spec) if slide.get("archetype") == "other"
    )
    warnings: list[str] = list(below_floor_warnings)
    if status == "not_run":
        warnings.append("pitch-rubric: judgment scores not supplied")
    elif status == "incomplete":
        missing = [
            dimension
            for dimension in RUBRIC_DIMENSIONS
            if dimensions.get(dimension) is None
        ]
        warnings.append(
            "pitch-rubric: incomplete judgment scores; missing " + ", ".join(missing)
        )
    warnings.extend(pitch_contract_warnings(spec))
    return {
        "status": status,
        "dimensions": dimensions,
        "floor": floor,
        "below_floor": below,
        "below_floor_warnings": below_floor_warnings,
        "other_pages": other_pages,
        "warnings": warnings,
    }
