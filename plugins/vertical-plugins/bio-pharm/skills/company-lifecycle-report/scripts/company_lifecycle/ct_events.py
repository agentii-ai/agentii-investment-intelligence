"""A-group CT registry milestone derivation (CT raw silver v2 → canonical 055 enum codes).

Mapping: CT_POST→DISC · CT_START→FPI{phase} · CT_PRIMARY/CT_END→END{phase} · CT_RESULTS→RESULT{phase} ·
CT_STOP→HOLD (FR-056). Announcement rule (FR-025 clarified): version_date of the first version in which the
milestone appears; single-version trials: first_posted if actual predates the version date; otherwise blank +
pending verification. Future-dated primary completion → `target` row; future completion dropped.
"""

from __future__ import annotations

from typing import Any

from . import config

TERMINAL_OUTCOMES = {"terminated", "withdrawn", "suspended"}


def phase_digit(phase_value: Any) -> tuple[int | None, bool]:
    """Return (phase digit, is_phase_4) for a ClinicalTrials.gov phase value."""
    if not phase_value:
        return None, False
    if phase_value in config.PHASE_DIGIT:
        return config.PHASE_DIGIT[phase_value], False
    if phase_value == "phase_4":
        return config.PHASE_4_DIGIT, True
    return None, False


def _version_phase_digit(version: dict, fallback: int) -> int:
    data = version.get("data") or {}
    p = data.get("phase")
    if not p and data.get("phases"):
        p = data["phases"][0]
    digit, _ = phase_digit(p)
    return digit if digit is not None else fallback


def _first_version_with_value(versions: list[dict], field: str, value: str) -> dict | None:
    for v in versions:
        if (v.get("data") or {}).get(field) == value:
            return v
    return None


def _first_version_nonnull(versions: list[dict], field: str) -> dict | None:
    for v in versions:
        val = (v.get("data") or {}).get(field)
        if val not in (None, "", []):
            return v
    return None


def _announcement(versions: list[dict], field: str, actual: str, first_posted: str) -> str:
    """FR-025 announcement rule for one milestone.

    Multi-version: version_date of the first version in which the milestone appears.
    Single-version: first_posted when actual predates the version date; otherwise blank (pending).
    """
    if not actual or not versions:
        return ""
    v = _first_version_with_value(versions, field, actual) or _first_version_nonnull(versions, field)
    if v is None:
        return ""
    vd = v.get("version_date") or ""
    if len(versions) == 1:
        if vd and actual < vd and first_posted and first_posted <= vd:
            return first_posted
        return ""
    return vd


def _trial_phase_raw(trial: dict) -> Any:
    versions = trial.get("versions") or []
    if versions:
        data = versions[-1].get("data") or {}
        if data.get("phase"):
            return data.get("phase")
        if data.get("phases"):
            return data["phases"][0]
    return (trial.get("entity") or {}).get("latest_phase")


def _trial_name(trial: dict) -> str:
    versions = trial.get("versions") or []
    if versions:
        acronym = (versions[-1].get("data") or {}).get("acronym")
        if acronym:
            return str(acronym)
    return trial.get("nct_id", "")


def derive_ct_events(
    trials: list[dict],
    as_of: str,
    trial_program: dict[str, str] | None = None,
) -> tuple[list[dict], list[dict]]:
    """Derive canonical A-group CT events from silver v2 trial records.

    Returns (events, gaps); events carry all 18 fields except `id` and `evidence`.
    """
    trial_program = trial_program or {}
    events: list[dict] = []
    gaps: list[dict] = []

    def add_event(trial: dict, *, code: str, stage: str, label: str, phase_label: str,
                  actual: str, announcement: str, target: str, note: str, field: str,
                  value: str, phase4: bool) -> None:
        ticker = trial.get("ticker", "")
        nct = trial.get("nct_id", "")
        extra = note
        if phase4:
            extra = (extra + "; " if extra else "") + "phase_4 (coded as phase-3 family; no phase-4 codes in enum)"
        events.append({
            "group": "A",
            "project": trial_program.get(nct, ""),
            "stage": stage,
            "code": code,
            "label": label,
            "phase": phase_label,
            "actual": actual,
            "actualText": "",
            "announcement": announcement,
            "timeET": "",
            "target": target,
            "round": 0,
            "deal": "",
            "netM": None,
            "cashM": None,
            "note": extra,
            "source": f"https://clinicaltrials.gov/study/{nct}",
            "evidence": {
                "source_kind": "ct_silver_v2",
                "field": field,
                "value": value,
                "locator": f"{trial.get('file', '')}#{nct}".strip(),
            },
            "_ticker": ticker,
            "_nct": nct,
            "_registry_code": note.split(";")[0].split(" ")[0],
        })

    for trial in sorted(trials, key=lambda t: t.get("nct_id", "")):
        ticker = trial.get("ticker", "")
        nct = trial.get("nct_id", "")
        versions = trial.get("versions") or []
        if not versions:
            gaps.append({"kind": "no_versions", "ticker": ticker, "nct_id": nct})
            continue
        latest = versions[-1].get("data") or {}
        entity = trial.get("entity") or {}
        phase_raw = _trial_phase_raw(trial)
        digit, is_phase4 = phase_digit(phase_raw)
        if digit is None:
            gaps.append({"kind": "phase_unknown", "ticker": ticker, "nct_id": nct,
                         "detail": f"phase={phase_raw!r}"})
            continue
        if is_phase4:
            gaps.append({"kind": "phase_4", "ticker": ticker, "nct_id": nct,
                         "detail": "phase_4 mapped to phase-3 code family"})
        phase_label = config.PHASE_LABEL[4 if is_phase4 else digit]
        first_posted = entity.get("first_posted") or latest.get("first_posted") or ""
        name = _trial_name(trial)

        def stage_for(registry: str, v_digit: int) -> str:
            spec = config.CT_TO_CANONICAL[registry]
            if "stage_by_phase" in spec:
                return spec["stage_by_phase"][str(v_digit)]
            return spec["stage"]

        def code_for(registry: str, v_digit: int) -> str:
            return config.CT_TO_CANONICAL[registry]["code"].format(phase=v_digit)

        # ---- DISC (CT_POST) -------------------------------------------------
        if first_posted:
            add_event(
                trial, code="DISC", stage=stage_for("CT_POST", digit),
                label=f"{name} — trial registered", phase_label=phase_label,
                actual=first_posted, announcement=first_posted, target="",
                note="CT_POST", field="first_posted", value=first_posted, phase4=False,
            )
        else:
            gaps.append({"kind": "missing_date", "ticker": ticker, "nct_id": nct,
                         "detail": "first_posted missing"})

        # ---- START (CT_START → FPI{phase}) ---------------------------------
        start_date = latest.get("start_date")
        if start_date and start_date <= as_of:
            v = _first_version_with_value(versions, "start_date", start_date) or versions[-1]
            v_digit = _version_phase_digit(v, digit)
            ann = _announcement(versions, "start_date", start_date, first_posted)
            add_event(
                trial, code=code_for("CT_START", v_digit), stage=stage_for("CT_START", v_digit),
                label=f"{name} — study start", phase_label=config.PHASE_LABEL[4 if phase_raw == "phase_4" else v_digit],
                actual=start_date, announcement=ann, target="",
                note="CT_START", field="start_date", value=start_date,
                phase4=(phase_raw == "phase_4"),
            )
        elif start_date and start_date > as_of:
            gaps.append({"kind": "future_date_dropped", "ticker": ticker, "nct_id": nct,
                         "detail": f"start_date={start_date} > as_of"})

        # ---- PRIMARY / END (CT_PRIMARY, CT_END → END{phase}) --------------
        pcd = latest.get("primary_completion_date")
        cd = latest.get("completion_date")
        primary_emitted = False
        end_payloads: list[tuple[str, str, int, str]] = []  # (registry, field, v_digit, value)
        if pcd:
            if pcd <= as_of:
                primary_emitted = True
                v = _first_version_with_value(versions, "primary_completion_date", pcd) or versions[-1]
                end_payloads.append(("CT_PRIMARY", "primary_completion_date",
                                     _version_phase_digit(v, digit), pcd))
            else:
                # future primary completion -> target row (no effective date)
                v = versions[-1]
                v_digit = _version_phase_digit(v, digit)
                add_event(
                    trial, code=code_for("CT_PRIMARY", v_digit),
                    stage=stage_for("CT_PRIMARY", v_digit),
                    label=f"{name} — primary completion target",
                    phase_label=phase_label, actual="", announcement="", target=pcd,
                    note="CT_PRIMARY target", field="primary_completion_date", value=pcd,
                    phase4=(phase_raw == "phase_4"),
                )
        if cd and cd <= as_of:
            v = _first_version_with_value(versions, "completion_date", cd) or versions[-1]
            end_payloads.append(("CT_END", "completion_date", _version_phase_digit(v, digit), cd))
        # future completion_date is dropped (kept in trial inventory)

        if end_payloads:
            # dedupe: same date from CT_PRIMARY and CT_END -> one event, both codes in note
            by_date: dict[str, list[tuple[str, str, int]]] = {}
            for registry, field, v_digit, value in end_payloads:
                by_date.setdefault(value, []).append((registry, field, v_digit))
            for value, regs in by_date.items():
                registries = [r for r, _, _ in regs]
                primary_reg = next((r for r in regs if r[0] == "CT_PRIMARY"), regs[0])
                registry, field, v_digit = primary_reg
                ann = _announcement(versions, field, value, first_posted)
                note = "; ".join(registries)
                code = code_for("CT_PRIMARY", v_digit)
                stage = stage_for("CT_PRIMARY", v_digit)
                add_event(
                    trial, code=code, stage=stage,
                    label=f"{name} — study completion" if len(registries) > 1 else
                          (f"{name} — primary completion" if registry == "CT_PRIMARY" else f"{name} — study completion"),
                    phase_label=config.PHASE_LABEL[4 if phase_raw == "phase_4" else v_digit],
                    actual=value, announcement=ann, target="", note=note,
                    field=field, value=value, phase4=(phase_raw == "phase_4"),
                )

        # ---- RESULTS (CT_RESULTS → RESULT{phase}) -------------------------
        result_date = ""
        result_v: dict | None = None
        prev_has = False
        for v in versions:
            data = v.get("data") or {}
            has = bool(data.get("has_results") or data.get("has_results_posted"))
            if has and not prev_has:
                result_v = v
                result_date = v.get("version_date") or ""
                break
            prev_has = has
        if result_v is not None and result_date and result_date <= as_of:
            v_digit = _version_phase_digit(result_v, digit)
            add_event(
                trial, code=code_for("CT_RESULTS", v_digit), stage=stage_for("CT_RESULTS", v_digit),
                label=f"{name} — results posted",
                phase_label=config.PHASE_LABEL[4 if phase_raw == "phase_4" else v_digit],
                actual=result_date, announcement=result_date, target="",
                note="CT_RESULTS", field="has_results", value="true",
                phase4=(phase_raw == "phase_4"),
            )
        elif not result_date or result_date > as_of:
            gaps.append({"kind": "results_posted_date_unavailable", "ticker": ticker,
                         "nct_id": nct})

        # ---- STOP (CT_STOP → HOLD) ----------------------------------------
        outcome = entity.get("trial_outcome") or ""
        stop_date = entity.get("trial_outcome_event_date") or ""
        if outcome in TERMINAL_OUTCOMES and stop_date:
            if stop_date <= as_of:
                ann = ""
                v_term = next((v for v in versions
                               if ((v.get("data") or {}).get("overall_status") in TERMINAL_OUTCOMES)), None)
                if v_term is not None and v_term.get("version_date"):
                    vd = v_term["version_date"]
                    if len(versions) == 1:
                        ann = first_posted if (stop_date < vd and first_posted and first_posted <= vd) else ""
                    else:
                        ann = vd
                why = entity.get("why_stopped") or latest.get("why_stopped") or ""
                note = f"CT_STOP ({outcome})"
                if why:
                    note += f" — why_stopped: {why}"
                add_event(
                    trial, code="HOLD", stage=stage_for("CT_STOP", digit),
                    label=f"{name} — stopped ({outcome})", phase_label=phase_label,
                    actual=stop_date, announcement=ann, target="",
                    note=note, field="trial_outcome_event_date", value=stop_date,
                    phase4=(phase_raw == "phase_4"),
                )

    return events, gaps
