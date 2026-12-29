"""Program construction: normalized drug × indication pairs from CT trials (FR-012 / FR-026 / D7).

- Drug candidates come from `drug_names` + intervention names of type drug.
- Placebo/vehicle/sham/comparator terms are dropped.
- If any candidate appears in the brief title, only the title-matched drug(s) are kept; else the official
  title; this excludes probe/comparator drugs such as the midazolam PK probe.
- Name normalization: lowercase; strip `randomized: … mg` prefixes, `[14C]-` tags, dosage forms, salt suffixes;
  `(code)` alias pairs are recorded so both aliases resolve to the same key.
- Indication: normalized `conditions`; `mesh_terms.condition_mesh` when a trial has >3 conditions.
- Non-trial pipeline paths (preclinical/discovery) are never invented from CT — recorded as coverage_gap.
"""

from __future__ import annotations

import re
from typing import Any

from . import config


def _clean(name: str) -> str:
    s = (name or "").strip()
    s = config.RADIOLABEL_RE.sub("", s)
    s = config.DOSE_PREFIX_RE.sub("", s)
    s = config.TRAILING_PAREN_RE.sub("", s)
    s = config.DOSAGE_FORM_RE.sub("", s)
    s = config.SALT_SUFFIX_RE.sub("", s)
    s = re.sub(r"[®™]", "", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def normalize_drug(name: str) -> tuple[str, list[str]]:
    """Return (primary key, alias keys) after normalization; ('', []) for placebo/probe-only entries."""
    raw = (name or "").strip()
    if not raw:
        return "", []
    if config.PLACEBO_RE.search(raw):
        return "", []
    alias = ""
    m = config.PAREN_ALIAS_RE.match(raw)
    if m:
        raw_base, alias = m.group(1), m.group(2)
    else:
        raw_base = raw
    primary = _clean(raw_base)
    aliases = [_clean(alias)] if alias else []
    aliases = [a for a in aliases if a and a != primary]
    if not primary:
        return "", []
    return primary, aliases


def normalize_condition(cond: str) -> str:
    s = (cond or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def _trial_conditions(data: dict) -> list[str]:
    conditions = [c for c in (data.get("conditions") or []) if c]
    if len(conditions) > 3:
        mesh = data.get("mesh_terms") or {}
        cond_mesh = mesh.get("condition_mesh") if isinstance(mesh, dict) else None
        if cond_mesh:
            return [str(c) for c in cond_mesh]
    return [str(c) for c in conditions]


def _trial_drug_candidates(data: dict) -> list[str]:
    names: list[str] = []
    for n in (data.get("drug_names") or []):
        if isinstance(n, str) and n.strip():
            names.append(n)
    for iv in (data.get("interventions") or []):
        if isinstance(iv, dict) and (iv.get("type") or "").lower() == "drug":
            nm = iv.get("name")
            if isinstance(nm, str) and nm.strip():
                names.append(nm)
    # de-dup preserving order
    seen = set()
    out = []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def _title_match(drug_keys: list[tuple[str, list[str]]], data: dict) -> list[tuple[str, list[str]]]:
    brief = (data.get("brief_title") or "").lower()
    official = (data.get("official_title") or "").lower()

    def matches(keys, title):
        hit = []
        for primary, aliases in keys:
            for token in [primary, *aliases]:
                if token and token in title:
                    hit.append((primary, aliases))
                    break
        return hit

    hit = matches(drug_keys, brief)
    if not hit and official:
        hit = matches(drug_keys, official)
    return hit or drug_keys


def trial_drugs(data: dict) -> tuple[list[str], list[str], list[str]]:
    """Return (kept drug keys, all alias keys, ambiguous flag list)."""
    cands = _trial_drug_candidates(data)
    keys: list[tuple[str, list[str]]] = []
    aliases: list[str] = []
    for raw in cands:
        primary, als = normalize_drug(raw)
        if not primary:
            continue
        keys.append((primary, als))
        aliases.extend(als)
    if not keys:
        return [], aliases, []
    matched = _title_match(keys, data)
    kept: list[str] = []
    for primary, _ in matched:
        if primary not in kept:
            kept.append(primary)
    return kept, aliases, []


def _application_string(app_no: str) -> str:
    m = re.match(r"^([A-Za-z]+)\s*(\d+)$", (app_no or "").strip())
    if m:
        return f"{m.group(1).upper()} {m.group(2)}"
    return (app_no or "").strip()


def _approval_drug_key(description: str) -> str:
    desc = (description or "").strip()
    head = desc.split("(")[0].split("—")[0].strip()
    key, _ = normalize_drug(head)
    return key


def build_programs(trials: list[dict], fda_approval_rows: list[dict] | None = None) -> dict[str, Any]:
    """Build programs[] + trial→program map from CT trials.

    Returns {"programs": [...], "trial_program": {nct: pid}, "gaps": [...], "ambiguous": [...]}.
    """
    fda_approval_rows = fda_approval_rows or []
    pairs: dict[tuple[str, str], dict] = {}
    trial_pairs: dict[str, list[tuple[str, str]]] = {}
    ambiguous: list[str] = []
    gaps: list[dict] = []

    for trial in sorted(trials, key=lambda t: t.get("nct_id", "")):
        nct = trial.get("nct_id", "")
        ticker = trial.get("ticker", "")
        versions = trial.get("versions") or []
        data = (versions[-1].get("data") if versions else {}) or {}
        drug_keys, alias_keys, _ = trial_drugs(data)
        conditions = _trial_conditions(data)
        cond_keys = []
        for c in conditions:
            ck = normalize_condition(c)
            if ck and ck not in cond_keys:
                cond_keys.append(ck)
        if not drug_keys:
            gaps.append({"kind": "no_drug", "ticker": ticker, "nct_id": nct})
            continue
        if not cond_keys:
            gaps.append({"kind": "no_condition", "ticker": ticker, "nct_id": nct})
            continue
        if len(drug_keys) > 1:
            ambiguous.append(nct)
        tp: list[tuple[str, str]] = []
        for dk in drug_keys:
            for ck in cond_keys:
                pair = (dk, ck)
                if pair not in pairs:
                    pairs[pair] = {"drug": dk, "indication": ck, "aliases": set()}
                pairs[pair]["aliases"].update(alias_keys)
                if pair not in tp:
                    tp.append(pair)
        trial_pairs[nct] = tp

    # approval attach: drug key -> (route, application)
    approval_map: dict[str, tuple[str, str]] = {}
    for row in sorted(fda_approval_rows or [], key=lambda r: (r.get("decision_date") or "", r.get("application_number") or "")):
        key = _approval_drug_key(row.get("description") or "")
        if not key or key in approval_map:
            continue
        app_no = row.get("application_number") or ""
        prefix = re.match(r"^([A-Za-z]+)", app_no)
        route = prefix.group(1).upper() if prefix else "clinical"
        if route not in ("NDA", "BLA"):
            route = "clinical"
        application_map = _application_string(app_no) if app_no else ""
        approval_map[key] = (route, application_map)

    programs: list[dict] = []
    pair_to_pid: dict[tuple[str, str], str] = {}
    for i, pair in enumerate(sorted(pairs.keys()), start=1):
        pid = f"P{i}"
        info = pairs[pair]
        route, application = approval_map.get(pair[0], ("clinical", ""))
        programs.append({
            "id": pid,
            "drug": pair[0],
            "modality": "",
            "indication": pair[1],
            "route": route,
            "application": application,
        })
        pair_to_pid[pair] = pid

    trial_program: dict[str, str] = {}
    trial_programs: dict[str, list[str]] = {}
    for nct, tp in trial_pairs.items():
        trial_program[nct] = pair_to_pid[tp[0]]
        trial_programs[nct] = [pair_to_pid[p] for p in tp]

    return {
        "programs": programs,
        "trial_program": trial_program,
        "trial_programs": trial_programs,
        "gaps": gaps,
        "ambiguous": ambiguous,
        "pair_to_pid": pair_to_pid,
    }
