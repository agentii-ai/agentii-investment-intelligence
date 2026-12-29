#!/usr/bin/env python3
"""company_lifecycle_golden_compare.py — SC-021 golden comparison (spec 055).

Event-level comparison of a `company-lifecycle-report` output against the frozen
`golden-5ticker` fixture snapshot (spec 077 five-company bundles + findings, as-of
2026-12-27; copied into `specs/055-med-pharm-vertical/fixtures/golden-5ticker/`).

Match rule (055 clarify 2026-12-28): a derived event matches the baseline event on
`group` + `code` + `actual` (fallback `announcement`), as a multiset. The comparison
also reports the per-group counts and the coverage matrix; the gap-owner table is the
acceptance checklist.

Usage:
    python3 scripts/company_lifecycle_golden_compare.py \
        [--baseline DIR] [--candidate DIR] [--tickers RYTM,CRNX,...] \
        [--reasons FILE] [--out FILE] [--min-match-rate F]

Exit codes: 0 ok · 1 below the threshold · 2 input error.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT.parent / "specs" / "055-med-pharm-vertical" / "fixtures" / "golden-5ticker"
TICKERS = ["RYTM", "CRNX", "VRDN", "SLNO", "INSM"]
MATCH_RULE = "group + code + actual (fallback announcement)"


def _event_key(ev: dict) -> tuple[str, str, str]:
    """Match key: group + code + actual (fallback announcement)."""
    date = ev.get("actual") or ev.get("announcement") or ""
    return (str(ev.get("group") or ""), str(ev.get("code") or ""), str(date))


def _load_report(fixture_dir: Path, ticker: str) -> dict | None:
    path = fixture_dir / ticker / "report.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _compare_one(baseline: list[dict], candidate: list[dict]) -> dict[str, Any]:
    b = Counter(_event_key(e) for e in baseline)
    c = Counter(_event_key(e) for e in candidate)
    matched = sum(min(n, c[k]) for k, n in b.items())
    missing = [list(k) for k, n in sorted(b.items()) for _ in range(n - c.get(k, 0))]
    extra = [list(k) for k, n in sorted(c.items()) for _ in range(n - b.get(k, 0))]
    b_total = sum(b.values())
    c_total = sum(c.values())
    groups_b = Counter(k[0] for k in _keys(b))
    groups_c = Counter(k[0] for k in _keys(c))
    return {
        "baseline_events": b_total,
        "candidate_events": c_total,
        "matched": matched,
        "match_rate": round(matched / b_total, 4) if b_total else 1.0,
        "precision": round(matched / c_total, 4) if c_total else 1.0,
        "missing": missing,
        "extra": extra,
        "group_counts": {
            g: {"baseline": groups_b.get(g, 0), "candidate": groups_c.get(g, 0)}
            for g in sorted(set(groups_b) | set(groups_c))
        },
    }


def _keys(counter: Counter) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for key, n in counter.items():
        out.extend([key] * n)
    return out


def _read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _coverage_matrix_compare(base_dir: Path, cand_dir: Path, tickers: list[str]) -> dict:
    """Compare the findings coverage matrix (ticker, group, state, owner)."""
    import hashlib

    b_path = base_dir / "findings" / "coverage-matrix.csv"
    c_path = cand_dir / "findings" / "coverage-matrix.csv"
    b = _read_csv(b_path)
    c = _read_csv(c_path)
    if not b:
        return {"available": False, "reason": "baseline coverage-matrix.csv missing"}
    if not c:
        return {"available": False, "reason": "candidate coverage-matrix.csv missing",
                "baseline_rows": len(b)}
    b_map = {(r.get("ticker"), r.get("group")): r for r in b}
    c_map = {(r.get("ticker"), r.get("group")): r for r in c}
    diffs = []
    for key in sorted(set(b_map) | set(c_map)):
        br, cr = b_map.get(key), c_map.get(key)
        if br is None or cr is None:
            diffs.append({"ticker": key[0], "group": key[1],
                          "issue": "missing in candidate" if cr is None else "extra in candidate"})
            continue
        for field in ("derived_events", "state", "owner"):
            if str(br.get(field, "")) != str(cr.get(field, "")):
                diffs.append({"ticker": key[0], "group": key[1], "field": field,
                              "baseline": br.get(field), "candidate": cr.get(field)})
    return {
        "available": True,
        "baseline_sha256": hashlib.sha256(b_path.read_bytes()).hexdigest(),
        "candidate_sha256": hashlib.sha256(c_path.read_bytes()).hexdigest(),
        "rows": len(b),
        "differences": diffs,
        "match": not diffs,
    }


def _gap_owner_checklist(fixture_dir: Path) -> dict:
    rows = _read_csv(fixture_dir / "findings" / "gap-owner.csv")
    by_owner: Counter = Counter()
    by_state: Counter = Counter()
    for r in rows:
        by_owner[r.get("owner", "")] += 1
        by_state[r.get("state", "")] += 1
    return {
        "rows": len(rows),
        "by_owner": dict(by_owner),
        "by_state": dict(by_state),
        "rows_without_proposed_change": sum(
            1 for r in rows if not (r.get("proposed_change") or "").strip()),
    }


def _apply_reasons(result: dict, reasons: dict) -> None:
    """Attach a documented reason to every difference (optional `--reasons` JSON).

    Reasons shape: {"RYTM": [{"group": "A", "code": "DISC", "reason": "..."}]} or
    {"*": [{"group": "A", "reason": "data refresh"}]}. Undocumented differences are
    counted; the acceptance record requires zero undocumented differences.
    """
    def lookup(ticker: str, group: str, code: str, date: str) -> str | None:
        for scope in (ticker, "*"):
            for r in reasons.get(scope, []) or []:
                if r.get("group") and r.get("group") != group:
                    continue
                if r.get("code") and r.get("code") != code:
                    continue
                if r.get("date") and r.get("date") != date:
                    continue
                return r.get("reason")
        return None

    undocumented = 0
    for tk, tr in result["tickers"].items():
        documented = []
        for kind, items in (("missing", tr.get("missing") or []), ("extra", tr.get("extra") or [])):
            for group, code, date in items:
                reason = lookup(tk, group, code, date)
                if reason:
                    documented.append({"kind": kind, "group": group, "code": code,
                                       "date": date, "reason": reason})
                else:
                    undocumented += 1
        tr["documented_reasons"] = documented
        tr["undocumented_differences"] = (
            len(tr.get("missing") or []) + len(tr.get("extra") or []) - len(documented))
    result["undocumented_differences"] = undocumented


def compare(*, baseline_dir: Path, candidate_dir: Path | None = None,
            tickers: list[str] | None = None, reasons: dict | None = None) -> dict:
    baseline_dir = Path(baseline_dir)
    candidate_dir = Path(candidate_dir) if candidate_dir else baseline_dir
    tickers = tickers or TICKERS
    manifest = {}
    mpath = baseline_dir / "MANIFEST.json"
    if mpath.is_file():
        manifest = json.loads(mpath.read_text(encoding="utf-8"))

    result: dict[str, Any] = {
        "schema": "agentii-company-lifecycle-golden-compare/1",
        "match_rule": MATCH_RULE,
        "baseline": str(baseline_dir),
        "candidate": str(candidate_dir),
        "self_check": candidate_dir == baseline_dir,
        "as_of": manifest.get("as_of", "2026-12-27"),
        "tickers": {},
    }
    missing_tickers = []
    total_b = total_c = total_matched = 0
    for tk in tickers:
        b_report = _load_report(baseline_dir, tk)
        c_report = _load_report(candidate_dir, tk)
        if b_report is None or c_report is None:
            missing_tickers.append(tk)
            continue
        tr = _compare_one(b_report.get("events") or [], c_report.get("events") or [])
        result["tickers"][tk] = tr
        total_b += tr["baseline_events"]
        total_c += tr["candidate_events"]
        total_matched += tr["matched"]
    result["totals"] = {
        "tickers_compared": len(result["tickers"]),
        "baseline_events": total_b,
        "candidate_events": total_c,
        "matched": total_matched,
        "match_rate": round(total_matched / total_b, 4) if total_b else 0.0,
    }
    if missing_tickers:
        result["missing_tickers"] = missing_tickers
    result["coverage_matrix"] = _coverage_matrix_compare(baseline_dir, candidate_dir, tickers)
    result["gap_owner_checklist"] = _gap_owner_checklist(baseline_dir)
    if reasons:
        _apply_reasons(result, reasons)
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    ap.add_argument("--candidate", default=None)
    ap.add_argument("--tickers", default=None, help="comma-separated tickers")
    ap.add_argument("--reasons", default=None, help="JSON file of documented difference reasons")
    ap.add_argument("--out", default=None, help="write the comparison JSON here")
    ap.add_argument("--min-match-rate", type=float, default=0.0)
    args = ap.parse_args(argv)

    baseline = Path(args.baseline)
    if not baseline.is_dir():
        print(f"input error: baseline fixture dir not found: {baseline}", file=sys.stderr)
        return 2
    tickers = [t.strip().upper() for t in args.tickers.split(",")] if args.tickers else None
    reasons = None
    if args.reasons:
        rp = Path(args.reasons)
        if not rp.is_file():
            print(f"input error: reasons file not found: {rp}", file=sys.stderr)
            return 2
        reasons = json.loads(rp.read_text(encoding="utf-8"))

    result = compare(baseline_dir=baseline,
                     candidate_dir=Path(args.candidate) if args.candidate else None,
                     tickers=tickers, reasons=reasons)
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    t = result["totals"]
    print(f"golden compare: {t['tickers_compared']} tickers · baseline {t['baseline_events']} events · "
          f"matched {t['matched']} · match_rate {t['match_rate']}")
    for tk, tr in result["tickers"].items():
        print(f"  {tk}: {tr['matched']}/{tr['baseline_events']} matched "
              f"(match_rate {tr['match_rate']}, missing {len(tr['missing'])}, extra {len(tr['extra'])})")
    if args.min_match_rate and t["match_rate"] < args.min_match_rate:
        print(f"FAIL: match_rate {t['match_rate']} < {args.min_match_rate}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
