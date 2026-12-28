#!/usr/bin/env python3
"""company_lifecycle_sixdim_compare.py — Biotech Stock Review 1.0 six-dimension golden comparison.

Spec 055 SC-021 / T160 (2026-12-28): compares a candidate per-company data JSON against the frozen
CRNX six-dimension golden baseline
(`specs/055-med-pharm-vertical/fixtures/company-lifecycle-six-dim/CRNX_六维复盘数据.json`) — CRNX only
(`golden-5ticker` stays legacy; `company_lifecycle_golden_compare.py` is the legacy comparator).

Checks (all six dimensions):
  - events   — multiset match on `group` + `code` + `actual` (fallback `announcement`);
  - daily    — the ⑤ daily OHLCV series, date by date (6 columns equal);
  - earnings — the ⑥ quarterly earnings rows (quarter · period · release · eps/epsEst/rev/revEst ·
               marks · session · sensitive);
  - programs — program ids;  trials — 10-column trial rows;
  - validation — the prepare.js port (`validate_company_json_1_0`) returns no problems;
  - generator  — the 1.0 `generate.cjs` renders the candidate offline (HTML payload written).

Usage:
    python3 scripts/company_lifecycle_sixdim_compare.py \
        [--baseline FILE_OR_DIR] [--candidate FILE] [--assets DIR] [--out FILE] [--min-match-rate F]

Exit codes: 0 ok · 1 below the threshold / invalid · 2 input error.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT.parent / "specs" / "055-med-pharm-vertical" / "fixtures" / "company-lifecycle-six-dim"
BASELINE_FILE = "CRNX_六维复盘数据.json"
TICKER = "CRNX"
MATCH_RULE = "group + code + actual (fallback announcement)"
ASSETS = (ROOT / "plugins" / "vertical-plugins" / "bio-pharm" / "skills" / "agentii"
          / "company-lifecycle-report" / "assets" / "biotech-stock-review")

sys.path.insert(0, str(ROOT / "scripts"))
import company_lifecycle_validate as clv  # noqa: E402

EARNINGS_FIELDS = ("quarter", "period", "release", "eps", "epsEst", "rev", "revEst",
                   "epsMark", "revMark", "session", "sensitive")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_baseline(path: Path) -> Path:
    if path.is_dir():
        path = path / BASELINE_FILE
    return path


def _event_key(ev: dict) -> tuple[str, str, str]:
    date = ev.get("actual") or ev.get("announcement") or ""
    return (str(ev.get("group") or ""), str(ev.get("code") or ""), str(date))


def _compare_events(baseline: list[dict], candidate: list[dict]) -> dict[str, Any]:
    b = Counter(_event_key(e) for e in baseline)
    c = Counter(_event_key(e) for e in candidate)
    matched = sum(min(n, c[k]) for k, n in b.items())
    missing = [list(k) for k, n in sorted(b.items()) for _ in range(n - c.get(k, 0))]
    extra = [list(k) for k, n in sorted(c.items()) for _ in range(n - b.get(k, 0))]
    b_total, c_total = sum(b.values()), sum(c.values())
    groups_b = Counter(k[0] for k in b.elements())
    groups_c = Counter(k[0] for k in c.elements())
    return {
        "baseline_events": b_total,
        "candidate_events": c_total,
        "matched": matched,
        "match_rate": round(matched / b_total, 4) if b_total else 1.0,
        "precision": round(matched / c_total, 4) if c_total else 1.0,
        "missing": missing,
        "extra": extra,
        "group_counts": {g: {"baseline": groups_b.get(g, 0), "candidate": groups_c.get(g, 0)}
                         for g in sorted(set(groups_b) | set(groups_c))},
    }


def _compare_daily(b: dict, c: dict) -> dict[str, Any]:
    bs = (b.get("daily") or {}).get("series") or []
    cs = (c.get("daily") or {}).get("series") or []
    b_map = {row[0]: row for row in bs if isinstance(row, list) and row}
    c_map = {row[0]: row for row in cs if isinstance(row, list) and row}
    common = sorted(set(b_map) & set(c_map))
    matched = sum(1 for d in common if b_map[d] == c_map[d])
    diffs = [{"date": d, "baseline": b_map[d], "candidate": c_map[d]}
             for d in common if b_map[d] != c_map[d]][:20]
    return {
        "baseline_rows": len(bs),
        "candidate_rows": len(cs),
        "matched": matched,
        "match_rate": round(matched / len(bs), 4) if bs else 1.0,
        "missing_dates": sorted(set(b_map) - set(c_map))[:20],
        "extra_dates": sorted(set(c_map) - set(b_map))[:20],
        "differences": diffs,
    }


def _compare_earnings(b: dict, c: dict) -> dict[str, Any]:
    br = {str(r.get("quarter")): r for r in (b.get("earnings") or []) if isinstance(r, dict)}
    cr = {str(r.get("quarter")): r for r in (c.get("earnings") or []) if isinstance(r, dict)}
    quarters = sorted(set(br) | set(cr))
    matched = 0
    diffs = []
    for q in quarters:
        rb, rc = br.get(q), cr.get(q)
        if rb is None or rc is None:
            diffs.append({"quarter": q, "issue": "missing in candidate" if rc is None else "extra in candidate"})
            continue
        bad = {f: {"baseline": rb.get(f), "candidate": rc.get(f)}
               for f in EARNINGS_FIELDS if rb.get(f) != rc.get(f)}
        if bad:
            diffs.append({"quarter": q, "fields": bad})
        else:
            matched += 1
    return {
        "baseline_quarters": len(br),
        "candidate_quarters": len(cr),
        "matched": matched,
        "match_rate": round(matched / len(br), 4) if br else 1.0,
        "differences": diffs[:20],
    }


def _compare_programs(b: dict, c: dict) -> dict[str, Any]:
    bi = sorted(str(p.get("id")) for p in (b.get("programs") or []) if isinstance(p, dict))
    ci = sorted(str(p.get("id")) for p in (c.get("programs") or []) if isinstance(p, dict))
    return {
        "baseline": len(bi), "candidate": len(ci), "match": bi == ci,
        "missing": sorted(set(bi) - set(ci)), "extra": sorted(set(ci) - set(bi)),
    }


def _compare_trials(b: dict, c: dict) -> dict[str, Any]:
    bt = Counter(json.dumps(t, ensure_ascii=False, sort_keys=True) for t in (b.get("trials") or []))
    ct = Counter(json.dumps(t, ensure_ascii=False, sort_keys=True) for t in (c.get("trials") or []))
    matched = sum(min(n, ct[k]) for k, n in bt.items())
    return {
        "baseline": sum(bt.values()), "candidate": sum(ct.values()), "matched": matched,
        "match_rate": round(matched / sum(bt.values()), 4) if bt else 1.0,
        "match": bt == ct,
    }


def _generator_roundtrip(candidate: Path, assets: Path) -> dict[str, Any]:
    """Run the 1.0 generate.cjs on the candidate data JSON (Node built-ins only, offline)."""
    gen = assets / "generate.cjs"
    if not gen.is_file():
        return {"ran": False, "ok": False, "reason": f"generate.cjs not found under {assets}"}
    try:
        with tempfile.TemporaryDirectory() as td:
            out_html = Path(td) / "review.html"
            proc = subprocess.run(
                ["node", str(gen), str(candidate), str(out_html)],
                capture_output=True, text=True, timeout=120, cwd=str(assets))
            ok = proc.returncode == 0 and out_html.is_file()
            payload_ok = ok and 'id="payload"' in out_html.read_text(encoding="utf-8", errors="ignore")
            return {
                "ran": True, "ok": ok and payload_ok,
                "returncode": proc.returncode,
                "stdout": (proc.stdout or "").strip()[:400],
                "stderr": (proc.stderr or "").strip()[:400],
                "html_bytes": out_html.stat().st_size if out_html.is_file() else 0,
            }
    except FileNotFoundError:
        return {"ran": False, "ok": False, "reason": "node not available"}
    except Exception as exc:  # noqa: BLE001
        return {"ran": True, "ok": False, "reason": str(exc)}


def compare(*, baseline: Path | None = None, candidate: Path | None = None,
            assets: Path | None = None, run_generator: bool = True) -> dict[str, Any]:
    baseline_path = _resolve_baseline(Path(baseline) if baseline else DEFAULT_BASELINE)
    candidate_path = Path(candidate) if candidate else baseline_path
    b_doc = _load(baseline_path)
    c_doc = _load(candidate_path)
    assets_dir = Path(assets) if assets else ASSETS

    events = _compare_events(b_doc.get("events") or [], c_doc.get("events") or [])
    daily = _compare_daily(b_doc, c_doc)
    earnings = _compare_earnings(b_doc, c_doc)
    programs = _compare_programs(b_doc, c_doc)
    trials = _compare_trials(b_doc, c_doc)
    validation = clv.validate_company_json_1_0(c_doc)
    result: dict[str, Any] = {
        "schema": "agentii-company-lifecycle-sixdim-compare/1",
        "ticker": TICKER,
        "match_rule": MATCH_RULE,
        "baseline": str(baseline_path),
        "candidate": str(candidate_path),
        "self_check": candidate_path.resolve() == baseline_path.resolve(),
        "events": events,
        "daily": daily,
        "earnings": earnings,
        "programs": programs,
        "trials": trials,
        "validation": {"ok": not validation, "problems": validation[:30]},
        "generator": _generator_roundtrip(candidate_path, assets_dir) if run_generator else {"ran": False},
        "totals": {
            "events_match_rate": events["match_rate"],
            "daily_match_rate": daily["match_rate"],
            "earnings_match_rate": earnings["match_rate"],
            "programs_match": programs["match"],
            "trials_match": trials["match"],
            "validation_ok": not validation,
            "generator_ok": False,
        },
    }
    result["totals"]["generator_ok"] = bool(result["generator"].get("ok"))
    result["totals"]["all_ok"] = bool(
        events["match_rate"] == 1.0 and daily["match_rate"] == 1.0
        and earnings["match_rate"] == 1.0 and programs["match"] and trials["match"]
        and not validation and (not run_generator or result["totals"]["generator_ok"]))
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    ap.add_argument("--candidate", default=None)
    ap.add_argument("--assets", default=str(ASSETS))
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-generator", action="store_true")
    ap.add_argument("--min-match-rate", type=float, default=0.0)
    args = ap.parse_args(argv)

    baseline = Path(args.baseline)
    if not _resolve_baseline(baseline).is_file():
        print(f"input error: baseline data JSON not found: {baseline}", file=sys.stderr)
        return 2
    if args.candidate and not Path(args.candidate).is_file():
        print(f"input error: candidate data JSON not found: {args.candidate}", file=sys.stderr)
        return 2

    result = compare(baseline=baseline, candidate=Path(args.candidate) if args.candidate else None,
                     assets=Path(args.assets), run_generator=not args.no_generator)
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    t = result["totals"]
    print(f"six-dim golden compare ({TICKER}): events {result['events']['matched']}/"
          f"{result['events']['baseline_events']} ({result['events']['match_rate']}) · daily "
          f"{result['daily']['matched']}/{result['daily']['baseline_rows']} · earnings "
          f"{result['earnings']['matched']}/{result['earnings']['baseline_quarters']} · programs "
          f"{result['programs']['match']} · trials {result['trials']['match']} · validation "
          f"{t['validation_ok']} · generator {t['generator_ok']}")
    if args.min_match_rate and t["events_match_rate"] < args.min_match_rate:
        print(f"FAIL: events match_rate {t['events_match_rate']} < {args.min_match_rate}", file=sys.stderr)
        return 1
    if not t["all_ok"]:
        print("FAIL: six-dimension golden comparison is not all_ok", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
