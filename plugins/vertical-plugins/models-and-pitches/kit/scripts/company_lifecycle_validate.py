#!/usr/bin/env python3
"""company_lifecycle_validate.py — validate a per-company lifecycle JSON.

Two validators live here:
  * `validate_company_json(doc)`      — the legacy four-category path (T100, SC-020 澄屿 fixture):
    the frozen canonical enum + CT_* → canonical mapping from `contracts/company-event-codes.md`.
  * `validate_company_json_1_0(doc)`  — the Biotech Stock Review 1.0 six-dimension data JSON
    (FR-B09, 2026-12-28 Round 5): the Python port of `prepare.js` (groups A–E, 1.0 code vocabulary,
    OHLCV invariants, earnings marks/session/reaction/sensitive, highlights, B kind defaulting,
    netM/periodAmount exclusivity, window bounds).

Public surface:
  load_enums()            -> (groups: {group: set(code)}, listing_types: set[str])   # legacy enum
  load_code_vocabulary()  -> {group: set(code)}                                     # 1.0 code table
  ct_to_canonical(registry_code, phase=None) -> str | None                          # legacy mapping
  validate_company_json(doc) -> list[str]   (empty list = valid; legacy four-category)
  validate_company_json_1_0(doc) -> list[str] (empty list = valid; six-dimension 1.0 data JSON)
  earnings_delta / earnings_mark / derive_session / default_b_kind / is_sensitive / derive_dates
  main(argv)              -> exit 0 valid / 1 invalid (prints the problems)

CT registry codes (`CT_POST` …) are mapped to the closed canonical enum (contracts/company-event-codes.md,
2026-12-28) on the legacy path: the raw `CT_*` code belongs in `note`, never in `code`; phase-4
milestones use the phase-3 code family (`FPI3` / `END3` / `RESULT3`) with `phase_4` in `note`.
Non-canonical reference codes (`DATA`, `FDA_HISTORY`, `NEGOTIATE`, `PLAN`, …) are narrative notes only
on the legacy path. The six-dimension path uses the 1.0 vocabulary instead — raw `CT_*` and reference
codes are ordinary codes there (Round 4/5, 2026-12-28).
"""
from __future__ import annotations

import datetime
import json
import math
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODES = ROOT / "contracts" / "company-event-codes.md"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
IDENTITY_FIELDS = ("company", "ticker", "cik", "listingType", "exchange")
EVENT_FIELDS = (
    "id", "group", "project", "stage", "code", "label", "phase", "actual",
    "actualText", "announcement", "timeET", "target", "round", "deal", "netM",
    "cashM", "note", "source",
)

# CT registry -> canonical mapping (contracts/company-event-codes.md, 2026-12-28).
# The original registry code is kept in `note`; `{phase}` is the trial phase digit.
CT_TO_CANONICAL = {
    "CT_POST": "DISC",
    "CT_START": "FPI{phase}",
    "CT_PRIMARY": "END{phase}",
    "CT_END": "END{phase}",
    "CT_RESULTS": "RESULT{phase}",
    "CT_STOP": "HOLD",
}
# Phase-4 registry milestones map to the phase-3 code family with `phase_4` in `note`.
PHASE_4_FAMILY = {"FPI3", "END3", "RESULT3"}
# Documented non-canonical reference bucket — narrative notes, never events[].code.
NON_CANONICAL_REFERENCE_CODES = {"DATA", "FDA_HISTORY", "NEGOTIATE", "PLAN", "CALL", "UPDATE"}


def ct_to_canonical(registry_code: str, phase: str | int | None = None) -> str | None:
    """Map a CT registry code (`CT_START`, …) to the closed canonical code.

    `{phase}` templates use the phase digit; phase 4 maps to the phase-3 family
    (`FPI3` / `END3` / `RESULT3`) — the note carries `phase_4`. Returns None when the
    code is unknown or a phase-dependent code has no valid phase digit (1/2/3/4).
    """
    tpl = CT_TO_CANONICAL.get(registry_code)
    if tpl is None:
        return None
    if "{phase}" not in tpl:
        return tpl
    digit = str(phase if phase is not None else "").strip()
    if digit not in ("1", "2", "3", "4"):
        return None
    if digit == "4":
        digit = "3"
    return tpl.format(phase=digit)


def load_enums(path: Path = CODES) -> tuple[dict[str, set[str]], set[str]]:
    """Parse the closed enums out of the contract markdown."""
    text = path.read_text(encoding="utf-8")
    groups: dict[str, set[str]] = {}
    for m in re.finditer(r"^### ([AQBCD]) — [^\n]*\n\n(.+)$", text, re.MULTILINE):
        groups[m.group(1)] = set(re.findall(r"`([A-Za-z0-9_]+)`", m.group(2)))
    lt = re.search(r"^### `listingType` enum\s*\n\n(.+)$", text, re.MULTILINE)
    listing = set(re.findall(r"`([A-Za-z0-9_-]+)`", lt.group(1))) if lt else set()
    return groups, listing


def _stage_ok(group: str, stage: str) -> bool:
    """Stage vocabulary: DD numbering / baseline for A; a fiscal-period label for
    Q; a transaction stage label (non-empty) for B/C/D."""
    if not isinstance(stage, str) or not stage.strip():
        return False
    if group == "Q":
        return bool(re.search(r"Q[1-4]|全年|FY|H[12]", stage))
    if group == "A":
        # DD numbering (single or range), or the baseline label (incl. the
        # source standard's Chinese label 基准)
        return bool(re.match(r"^(baseline|基准|(?:\d\.\d+(?:\s*[–\-/]\s*\d\.\d+)?))$", stage.strip()))
    return True


def validate_company_json(doc: object) -> list[str]:
    """Return a list of human-readable problems (empty = valid)."""
    groups, listing_types = load_enums()
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["document is not a JSON object"]
    for field in IDENTITY_FIELDS:
        if field not in doc:
            errors.append(f"missing identity field {field!r}")
    if not doc.get("company"):
        errors.append("company is empty")
    lt = doc.get("listingType", "")
    if lt and lt not in listing_types:
        errors.append(f"unknown listingType {lt!r}")
    for field in ("window", "programs", "events"):
        if field not in doc:
            errors.append(f"missing top-level field {field!r}")
    events = doc.get("events") or []
    if not isinstance(events, list):
        return errors + ["events is not a list"]
    seen: set[str] = set()
    for i, e in enumerate(events):
        if not isinstance(e, dict):
            errors.append(f"event[{i}] is not an object")
            continue
        eid = e.get("id") or f"[{i}]"
        if not e.get("id"):
            errors.append(f"event {eid}: missing id")
        elif e["id"] in seen:
            errors.append(f"event {eid}: duplicate id")
        seen.add(e.get("id", ""))
        g = e.get("group")
        if g not in groups:
            errors.append(f"event {eid}: unknown group {g!r}")
            continue
        code = e.get("code")
        if code not in groups[g]:
            if str(code) in CT_TO_CANONICAL:
                errors.append(
                    f"event {eid}: raw registry code {code!r} must be mapped to the canonical code "
                    f"(CT_* -> canonical mapping; original code kept in note)")
            elif str(code) in NON_CANONICAL_REFERENCE_CODES:
                errors.append(
                    f"event {eid}: non-canonical reference code {code!r} — keep it as a narrative note, "
                    f"never in events[].code")
            else:
                errors.append(f"event {eid}: code {code!r} not in group {g} enum")
        note = str(e.get("note") or "")
        if "phase_4" in note and code not in PHASE_4_FAMILY:
            errors.append(
                f"event {eid}: note carries phase_4 but code {code!r} is not a phase-3 family code "
                f"(FPI3 / END3 / RESULT3)")
        if not _stage_ok(g, e.get("stage", "")):
            errors.append(f"event {eid}: stage {e.get('stage')!r} invalid for group {g}")
        r = e.get("round")
        if r not in (None, 0, 1, 2):
            errors.append(f"event {eid}: round {r!r} not in 0/1/2")
        for f in ("actual", "announcement", "target"):
            v = e.get(f)
            if v and not DATE_RE.match(str(v)):
                errors.append(f"event {eid}: {f} {v!r} not YYYY-MM-DD")
        if e.get("actual") and e.get("actualText"):
            errors.append(f"event {eid}: both actual and actualText set")
    return errors


# ---------------------------------------------------------------------------
# Biotech Stock Review 1.0 (six-dimension) data JSON — prepare.js port (T153)
# ---------------------------------------------------------------------------

SIX_DIM_VERSION = "Biotech Stock Review 1.0"
SIX_DIM_GROUPS = ("A", "Q", "B", "C", "D", "E")
_URL_RE = re.compile(r'^https?://[^<>\s"]+$', re.IGNORECASE)
_QUARTER_RE = re.compile(r"^\d{4} Q[1-4]$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_SESSIONS = ("盘前", "盘中", "盘后")


def load_code_vocabulary(path: Path = CODES) -> dict[str, set[str]]:
    """Parse the Biotech Stock Review 1.0 code table (group -> codes) out of the contract."""
    text = path.read_text(encoding="utf-8")
    vocab: dict[str, set[str]] = {}
    for m in re.finditer(r"^\| `([AQBCDE])` \| (.+) \|$", text, re.MULTILINE):
        vocab[m.group(1)] = set(re.findall(r"`([A-Za-z0-9_]+)`", m.group(2)))
    return vocab


def _id_ok(s: object) -> bool:
    return isinstance(s, str) and bool(re.fullmatch(r"[A-Za-z0-9_.-]+", s))


def _day_ok(s: object) -> bool:
    if not isinstance(s, str) or not DATE_RE.match(s):
        return False
    try:
        return datetime.date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False


def _url_ok(s: object) -> bool:
    return not s or (isinstance(s, str) and bool(_URL_RE.match(s)))


def _num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _round_half_up(v: float, p: int) -> float:
    return float(Decimal(str(v)).quantize(Decimal(1).scaleb(-p), rounding=ROUND_HALF_UP))


def _sign(x: float) -> int:
    return (x > 0) - (x < 0)


def earnings_delta(actual, estimate, decimals: int):
    """actual − estimate at `decimals` precision (prepare.js `r[k+'Delta']`)."""
    if actual is None or estimate is None or not (_num(actual) and _num(estimate)):
        return None
    return round(_round_half_up(actual, decimals) - _round_half_up(estimate, decimals), decimals)


def earnings_mark(actual, estimate, decimals: int):
    """`+` above · `-` below · `*` equal · None when either side is null (prepare.js mark rule)."""
    d = earnings_delta(actual, estimate, decimals)
    if d is None:
        return None
    return "+" if d > 0 else "-" if d < 0 else "*"


def derive_session(release_time: str) -> str:
    """Session from the US-Eastern release time: <09:30 盘前 · >=16:00 盘后 · else 盘中."""
    if not release_time:
        return ""
    if release_time < "09:30":
        return "盘前"
    if release_time >= "16:00":
        return "盘后"
    return "盘中"


def default_b_kind(deal: str) -> str:
    """B-group `kind` defaulting: FO prefix -> FO · P0 prefix -> PIPE · ATM -> ATM · IPO -> IPO · else OTHER."""
    deal = deal or ""
    if deal.startswith("FO"):
        return "FO"
    if deal.startswith("P0"):
        return "PIPE"
    if deal.startswith("ATM"):
        return "ATM"
    if deal == "IPO":
        return "IPO"
    return "OTHER"


def is_sensitive(rev, rev_delta, alt_rev_est) -> bool:
    """True when the revenue mark flips under the alternative consensus estimate."""
    if rev_delta is None or not _num(alt_rev_est) or not _num(rev):
        return False
    return _sign(rev_delta) != _sign(_round_half_up(rev, 3) - _round_half_up(alt_rev_est, 3))


def validate_company_json_1_0(doc: object) -> list[str]:
    """Biotech Stock Review 1.0 six-dimension data JSON — the prepare.js rules as a problem list.

    Mirrors `工具/prepare.js` (and the skill copy `assets/biotech-stock-review/prepare.js`) without its
    normalising mutations: every rule violation is reported (empty list = valid).
    """
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["document is not a JSON object"]

    version = doc.get("version")
    if version not in (None, "", SIX_DIM_VERSION):
        errors.append(f"version {version!r} is not {SIX_DIM_VERSION!r}")
    ticker = doc.get("ticker")
    if not _id_ok(ticker):
        errors.append(f"ticker {ticker!r} is not a valid ticker")
    if not str(doc.get("company") or "").strip():
        errors.append("company is empty")

    w = doc.get("window") if isinstance(doc.get("window"), dict) else {}
    start = w.get("ipo")
    end = w.get("delist") or w.get("asOf")
    if not _day_ok(start):
        errors.append(f"window.ipo {start!r} is not a valid date YYYY-MM-DD")
    if not _day_ok(end):
        errors.append(f"window.delist/asOf {end!r} is not a valid date YYYY-MM-DD")
    if _day_ok(start) and _day_ok(end):
        if start > end:
            errors.append("window.ipo is later than the observation end")
        for k in ("delist", "close", "lastTrade", "maAnnouncement", "asOf"):
            v = w.get(k)
            if v:
                if not _day_ok(v):
                    errors.append(f"window.{k} {v!r} is not a valid date YYYY-MM-DD")
                elif not (start <= v <= end):
                    errors.append(f"window.{k} {v!r} is outside the listing observation window")
    if w.get("close") and w.get("maAnnouncement") and w["close"] < w["maAnnouncement"]:
        errors.append("window.close is earlier than window.maAnnouncement")
    if w.get("source") and not _url_ok(w["source"]):
        errors.append("window.source must be an http(s) URL")

    # ---- daily (⑤) -------------------------------------------------------
    daily = doc.get("daily") if isinstance(doc.get("daily"), dict) else {}
    if daily:
        if daily.get("currency") not in ("USD", "", None):
            errors.append("daily.currency must be USD")
        if daily.get("zone") not in ("America/New_York", "", None):
            errors.append("daily.zone must be America/New_York")
        if daily.get("unit") not in ("shares", "", None):
            errors.append("daily.unit must be shares")
        series = daily.get("series") or []
        if not isinstance(series, list):
            errors.append("daily.series must be an array")
            series = []
        last_bound = w.get("lastTrade") or end
        prev = ""
        for i, b in enumerate(series):
            if not (isinstance(b, list) and len(b) == 6):
                errors.append(f"daily.series[{i}] needs 6 columns [date, open, high, low, close, volume]")
                continue
            d, o, h, l, c, v = b
            if not _day_ok(d):
                errors.append(f"daily.series[{i}] date {d!r} is not a valid date")
                continue
            if _day_ok(start) and _day_ok(end):
                if not (d >= start and d <= last_bound and d > prev):
                    errors.append(f"daily.series[{i}] {d} is out of bounds, duplicated or out of order")
            if not all(_num(x) for x in (o, h, l, c)):
                errors.append(f"daily.series[{i}] {d}: open/high/low/close must be numbers")
            elif not (l > 0 and h >= max(o, c) and l <= min(o, c)):
                errors.append(f"daily.series[{i}] {d}: OHLCV invariant violated (h >= max(o,c), l <= min(o,c), l > 0)")
            if not (isinstance(v, int) and not isinstance(v, bool) and v > 0):
                errors.append(f"daily.series[{i}] {d}: volume must be a positive integer")
            prev = d
        for j, ref in enumerate(daily.get("references") or []):
            if not (isinstance(ref, list) and len(ref) >= 3 and isinstance(ref[0], str)):
                errors.append(f"daily.references[{j}] needs [id, name, url]")
            elif not _url_ok(ref[2]):
                errors.append(f"daily.references[{j}] url must be an http(s) URL")

    # ---- programs / trials ----------------------------------------------
    programs = doc.get("programs") or []
    if not isinstance(programs, list):
        errors.append("programs must be an array")
        programs = []
    ps: set[str] = set()
    for i, prog in enumerate(programs):
        if not isinstance(prog, dict):
            errors.append(f"programs[{i}] is not an object")
            continue
        pid = prog.get("id")
        if not _id_ok(pid) or pid in ps or not prog.get("drug") or not prog.get("indication"):
            errors.append(f"program {pid!r}: needs a unique id, drug and indication")
            continue
        ps.add(pid)
        dcard = prog.get("drugCard")
        if dcard and not (isinstance(dcard, str) and re.fullmatch(r"https://agentii\.ai/v/CHEMBL\d+/med1/page1", dcard)):
            errors.append(f"program {pid!r}: drugCard must be https://agentii.ai/v/CHEMBL<digits>/med1/page1")

    trials = doc.get("trials") or []
    if not isinstance(trials, list):
        errors.append("trials must be an array")
        trials = []
    for i, t in enumerate(trials):
        if not (isinstance(t, list) and len(t) == 10 and t[0] in ps and _id_ok(t[2])):
            errors.append(f"trials[{i}] needs 10 columns with a valid program id and registry id")
            continue
        for j in range(3, 9):
            if t[j] and not _day_ok(t[j]):
                errors.append(f"trials[{i}][{j}] {t[j]!r} is not a valid date YYYY-MM-DD")

    # ---- events ---------------------------------------------------------
    vocab = load_code_vocabulary()
    events = doc.get("events") or []
    if not isinstance(events, list):
        errors.append("events must be an array")
        events = []
    ids: set[str] = set()
    rel: dict[str, dict] = {}
    for i, e in enumerate(events):
        if not isinstance(e, dict):
            errors.append(f"events[{i}] is not an object")
            continue
        eid = e.get("id")
        label = eid if isinstance(eid, str) else f"[{i}]"
        if not _id_ok(eid) or eid in ids or e.get("group") not in SIX_DIM_GROUPS or not e.get("label"):
            errors.append(f"event {label}: missing fields or duplicate id")
            continue
        ids.add(eid)
        if not e.get("code") or e["code"] not in vocab.get(e["group"], set()):
            errors.append(f"event {label}: code {e.get('code')!r} not in the 1.0 vocabulary for group {e.get('group')}")
        if e.get("project") and e["project"] not in ps:
            errors.append(f"event {label}: project {e.get('project')!r} is not a program id")
        if not isinstance(e.get("alsoProjects") or [], list):
            errors.append(f"event {label}: alsoProjects must be an array")
        else:
            for ap in (e.get("alsoProjects") or []):
                if ap not in ps:
                    errors.append(f"event {label}: alsoProjects {ap!r} is not a program id")
        if not (e.get("actual") or e.get("announcement") or e.get("actualText")):
            errors.append(f"event {label}: needs actual, announcement or actualText")
        for k in ("actual", "announcement", "target"):
            if e.get(k) and not _day_ok(e[k]):
                errors.append(f"event {label}: {k} {e.get(k)!r} is not a valid date YYYY-MM-DD")
        for k in ("source", "source2", "timeSource"):
            if e.get(k) and not _url_ok(e[k]):
                errors.append(f"event {label}: {k} must be an http(s) URL")
        for k in ("netM", "cashM", "periodAmount"):
            if e.get(k) is not None and not _num(e[k]):
                errors.append(f"event {label}: {k} must be a number or null")
        g = e["group"]
        if g == "E":
            if not e.get("announcement"):
                errors.append(f"event {label}: group E needs an announcement (release) date")
            elif e["announcement"] in rel:
                errors.append(f"event {label}: duplicate E-group release date {e['announcement']}")
            else:
                rel[e["announcement"]] = e
        if g == "B" and e.get("netM") is not None and e.get("periodAmount") is not None:
            errors.append(f"event {label}: netM and periodAmount are mutually exclusive on one row")

    # ---- earnings (⑥) ---------------------------------------------------
    earnings = doc.get("earnings") or []
    if not isinstance(earnings, list):
        errors.append("earnings must be an array")
        earnings = []
    used: set[str] = set()
    fiscal: set[str] = set()
    for i, r in enumerate(earnings):
        if not isinstance(r, dict):
            errors.append(f"earnings[{i}] is not an object")
            continue
        d = r.get("release")
        p = r.get("period")
        quarter = r.get("quarter")
        tag = quarter if isinstance(quarter, str) and quarter else f"[{i}]"
        if not _day_ok(d):
            errors.append(f"earnings {tag}: release {d!r} is not a valid date YYYY-MM-DD")
        if not _day_ok(p):
            errors.append(f"earnings {tag}: period {p!r} is not a valid date YYYY-MM-DD")
        if not isinstance(quarter, str) or not _QUARTER_RE.match(quarter):
            errors.append(f"earnings {tag}: quarter must be YYYY Qn")
        if _day_ok(d) and _day_ok(p) and _day_ok(start) and _day_ok(end):
            if not (p <= d and d >= start and d <= end):
                errors.append(f"earnings {tag}: period/release out of order or outside the window")
        if isinstance(d, str) and d in used:
            errors.append(f"earnings {tag}: duplicate release date {d}")
        if isinstance(quarter, str) and quarter in fiscal:
            errors.append(f"earnings {tag}: duplicate quarter")
        if isinstance(d, str):
            used.add(d)
        if isinstance(quarter, str):
            fiscal.add(quarter)
        for k in ("filing", "schedule"):
            if r.get(k) and not _day_ok(r[k]):
                errors.append(f"earnings {tag}: {k} {r.get(k)!r} is not a valid date YYYY-MM-DD")
        for k in ("statement", "sec8k", "secForm", "epsSource", "revSource", "altRevSource",
                  "scheduleSource", "callSource", "timingSource"):
            if r.get(k) and not _url_ok(r[k]):
                errors.append(f"earnings {tag}: {k} must be an http(s) URL")
        rt = r.get("releaseTime") or ""
        if rt and not _TIME_RE.match(rt):
            errors.append(f"earnings {tag}: releaseTime {rt!r} must be HH:MM")
        sess = r.get("session") or ""
        if sess and sess not in _SESSIONS:
            errors.append(f"earnings {tag}: session {sess!r} must be 盘前, 盘中 or 盘后")
        if rt:
            derived_session = derive_session(rt)
            if not sess:
                errors.append(f"earnings {tag}: session missing for releaseTime {rt}")
            elif sess != derived_session:
                errors.append(f"earnings {tag}: session {sess!r} != derived {derived_session!r}")
        ev = rel.get(d) if isinstance(d, str) else None
        rid = r.get("id")
        if ev is not None:
            if rid and rid != ev.get("id"):
                errors.append(f"earnings {tag}: id {rid!r} conflicts with the E-group event id {ev.get('id')!r}")
        elif rid:
            if not _id_ok(rid):
                errors.append(f"earnings {tag}: id {rid!r} is not a valid id")
            elif rid in ids:
                errors.append(f"earnings {tag}: id {rid!r} conflicts with an event id")
        for k, dec in (("eps", 2), ("rev", 3)):
            x, y = r.get(k), r.get(k + "Est")
            if not (x is None or _num(x)):
                errors.append(f"earnings {tag}: {k} must be a number or null")
            if not (y is None or _num(y)):
                errors.append(f"earnings {tag}: {k}Est must be a number or null")
            mark = earnings_mark(x, y, dec)
            if r.get(k + "Mark") != mark:
                errors.append(f"earnings {tag}: {k}Mark {r.get(k + 'Mark')!r} != derived {mark!r}")
        if "sensitive" in r:
            exp_sensitive = is_sensitive(r.get("rev"), r.get("revDelta"), r.get("altRevEst"))
            if bool(r.get("sensitive")) != exp_sensitive:
                errors.append(f"earnings {tag}: sensitive {r.get('sensitive')!r} != derived {exp_sensitive}")

    for d in rel:
        if d not in used:
            errors.append(f"E-group event {d}: no matching earnings record (quarterly results missing)")

    for i, row in enumerate(doc.get("earningsNotices") or []):
        if not (isinstance(row, list) and len(row) >= 4):
            errors.append(f"earningsNotices[{i}] needs [date, title, note, url]")
            continue
        if not _day_ok(row[0]):
            errors.append(f"earningsNotices[{i}] date {row[0]!r} is not a valid date YYYY-MM-DD")
        if not _url_ok(row[3]):
            errors.append(f"earningsNotices[{i}] url must be an http(s) URL")

    # ---- highlights -----------------------------------------------------
    for i, v in enumerate(doc.get("highlights") or []):
        if not (isinstance(v, list) and len(v) == 4 and v[3] in SIX_DIM_GROUPS and v[1]):
            errors.append(f"highlights[{i}] needs [date, title, note, group]")
            continue
        if not _day_ok(v[0]):
            errors.append(f"highlights[{i}] date {v[0]!r} is not a valid date YYYY-MM-DD")
        elif not any(e.get("announcement") == v[0] and e.get("group") == v[3] for e in events if isinstance(e, dict)):
            errors.append(f"highlights[{i}] {v[0]} does not match any event announcement in group {v[3]}")

    return errors


def derive_dates(doc: dict) -> list[list[str]]:
    """The 1.0 `dates` date markers (prepare.js): [date, label] pairs, sorted ascending."""
    w = doc.get("window") or {}
    events = [e for e in (doc.get("events") or []) if isinstance(e, dict)]
    start = w.get("ipo") or ""
    end = w.get("delist") or w.get("asOf") or ""

    def find(code: str, field: str) -> str:
        for e in events:
            v = e.get(field) or ""
            if e.get("code") == code and v and start <= v <= end:
                return v
        return ""

    ma_ann = w.get("maAnnouncement") or find("MA_ANN", "announcement")
    close = w.get("close") or find("MA_CLOSE", "actual")
    marks: dict[str, str] = {}

    def put(d: str, t: str) -> None:
        if d and start <= d <= end:
            marks[d] = f"{marks[d]} / {t}" if d in marks else t

    put(start, "首日交易")
    put(find("SUB", "announcement"), "递交公告")
    put(find("APPROVAL", "announcement"), "FDA 批准")
    put(ma_ann, "收购公告")
    put(w.get("lastTrade") or "", "最后交易")
    put(close, "并购交割")
    if w.get("delist"):
        put(w["delist"], "摘牌 · 推算" if "推算" in str(w.get("delistBasis") or "") else "摘牌")
    elif end and end not in marks:
        put(end, "截至日")
    return [[d, marks[d]] for d in sorted(marks)]



def _is_six_dimension(doc: object) -> bool:
    """True when the document is a Biotech Stock Review 1.0 six-dimension data JSON."""
    if not isinstance(doc, dict):
        return False
    if doc.get("version") == SIX_DIM_VERSION:
        return True
    return any(k in doc for k in ("daily", "earnings", "earningsNotices", "earningsBasis"))


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    path = Path(argv[0]) if argv else None
    if path is None:
        print("usage: company_lifecycle_validate.py <company_lifecycle.json>", file=sys.stderr)
        return 2
    doc = json.loads(path.read_text(encoding="utf-8"))
    one_point_zero = _is_six_dimension(doc)
    problems = validate_company_json_1_0(doc) if one_point_zero else validate_company_json(doc)
    if problems:
        for p in problems[:30]:
            print(p, file=sys.stderr)
        print(f"FAIL: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    kind = "Biotech Stock Review 1.0" if one_point_zero else "four-category (legacy)"
    print(f"OK: {path} ({len(doc.get('events', []))} events) validates ({kind})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
