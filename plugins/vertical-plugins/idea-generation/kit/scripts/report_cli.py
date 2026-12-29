#!/usr/bin/env python3
"""report_cli.py — the deterministic CLI for spec 072 (T005).

The skill (`agentii.report`) owns the LLM steps: outline, body, front matter.
This CLI owns the deterministic steps:

    pack      bundle the thesis sources + metrics
    validate  run the gate chain and report the first blocking finding
    assemble  run the gate chain, inject the template, write the deliverable HTML
    render    Chrome headless → PDF + per-page PNGs + manifest
    measure   Chrome real-layout measurement (cover rects, fill, overflow)

Exit codes (contracts/report-cli.md §5): 0 clean · 1 missing input · 2 gate
failure · 3 render dependency missing · 4 stale pin · 5 partial success under
`both`. A non-zero exit names the failing artifact and the remedy.

The `--format` choice is `report|deck|both` (default `report`). The report type
itself is declared in `report/report.json`; a flag never overrides the type.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import synthesize_report  # noqa: E402
import render_report  # noqa: E402
import report_types as rt  # noqa: E402
import report_v2  # noqa: E402

FORMATS = ("report", "deck", "both")


class CliError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _thesis(path: str) -> Path:
    # Resolve `.`/relative paths: a raw Path(".").name is "" and would produce a
    # manifest report_id of `::thematic::report`, which the schema rejects.
    thesis = Path(path).expanduser().resolve()
    if not thesis.is_dir():
        raise CliError(1, f"thesis directory not found: {thesis}")
    return thesis


def _declaration(thesis: Path) -> dict:
    f = thesis / "report" / "report.json"
    if not f.is_file():
        raise CliError(
            1,
            "report/report.json not found. Declare a report type before pack: "
            '{"report_type": "thematic|tracker|takeaways|market_share", '
            '"format": "report|deck|both"}. There is no default type.')
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise CliError(1, f"{f}: not valid JSON: {exc}") from exc
    if not isinstance(doc, dict) or not doc.get("report_type"):
        raise CliError(1, f"{f}: must contain a non-empty report_type")
    try:
        registry = rt.load_registry()
        type_def = rt.get_type(registry, str(doc["report_type"]))
    except rt.RegistryError as exc:
        raise CliError(1, str(exc)) from exc
    return doc, type_def, registry


def _format(args, thesis: Path | None = None) -> str:
    """`--format` overrides the declared format; it never overrides the type.

    With no flag, the declaration's `format` wins (`report` when the thesis is
    legacy and has no declaration). A flag is an explicit choice for this run.
    """
    fmt = getattr(args, "format", None)
    if not fmt and thesis is not None:
        decl = thesis / "report" / "report.json"
        if decl.is_file():
            try:
                fmt = json.loads(decl.read_text(encoding="utf-8")).get("format")
            except ValueError:
                fmt = None
    fmt = fmt or "report"
    if fmt not in FORMATS:
        raise CliError(1, f"--format must be one of {'|'.join(FORMATS)}, got {fmt!r}")
    return fmt


def _validate_one(thesis: Path, artifact: str) -> list[str]:
    if artifact == "report":
        if (thesis / "report" / "report.json").is_file():
            return report_v2.validate_v2(thesis, "report")
        # Legacy path: the existing assembler runs the report gates in order.
        synthesize_report.assemble(thesis, check_only=True)
        return []
    import check_deck
    return check_deck.validate(thesis)


def _validate(thesis: Path, artifact: str) -> int:
    """Run the gate chain and print the first blocking finding.

    `both` gates each output independently: the passing output is still
    deliverable, and the blocked one is named (exit 5), never silently dropped.
    """
    try:
        targets = ("report", "deck") if artifact == "both" else (artifact,)
        failures: dict[str, str] = {}
        for target in targets:
            try:
                problems = _validate_one(thesis, target)
            except report_v2.StaleFrontMatterError as exc:
                if len(targets) == 1:
                    raise CliError(4, str(exc)) from exc
                failures[target] = str(exc)
                continue
            except (synthesize_report.ContentMissingError,
                    report_v2.FrontMatterError) as exc:
                if len(targets) == 1:
                    raise
                failures[target] = str(exc)
                continue
            except ValueError as exc:
                # A legacy path raises its gate failure rather than returning it;
                # under `both` that is still a blocked output, not a whole-run fail.
                if len(targets) == 1:
                    raise
                failures[target] = str(exc)
                continue
            if problems:
                failures[target] = (f"{target} gate failed:\n- "
                                    + "\n- ".join(problems))
        if not failures:
            return 0
        if len(targets) == 1:
            raise ValueError(failures[targets[0]])
        detail = "\n".join(failures.values())
        if len(failures) == len(targets):
            raise ValueError(detail)
        raise CliError(5, "partial: " + detail)
    except (synthesize_report.ContentMissingError, report_v2.FrontMatterError) as exc:
        raise CliError(1, str(exc)) from exc
    except ValueError as exc:
        raise CliError(2, str(exc)) from exc


def _assemble(thesis: Path, fmt: str, out: str | None) -> int:
    """Assemble one or both outputs; `both` is gated independently (exit 5)."""
    targets = ("report", "deck") if fmt == "both" else (fmt,)
    failures: dict[str, str] = {}
    for target in targets:
        try:
            if target == "report":
                if (thesis / "report" / "report.json").is_file():
                    path, _shash, degraded = report_v2.assemble_v2(
                        thesis, out_path=Path(out) if out else None)
                else:
                    path, _shash, degraded = synthesize_report.assemble(
                        thesis, out_path=Path(out) if out else None)
                print(f"{'DEGRADED' if degraded else 'OK'} {path}")
                if degraded:
                    # A markdown fallback is not a delivered report (FR-056):
                    # the overflow gate never found a page shape that fits.
                    raise ValueError(
                        "report layout could not be fitted at any font tier; a "
                        "markdown fallback was written instead of a deliverable. "
                        "Split or trim the over-full pages, then re-assemble.")
            else:
                import check_deck
                print(f"OK {check_deck.assemble_deck(thesis)}")
        except report_v2.StaleFrontMatterError as exc:
            if len(targets) == 1:
                raise CliError(4, str(exc)) from exc
            failures[target] = str(exc)
        except (synthesize_report.ContentMissingError,
                report_v2.FrontMatterError) as exc:
            if len(targets) == 1:
                raise CliError(1, str(exc)) from exc
            failures[target] = str(exc)
        except ValueError as exc:
            if len(targets) == 1:
                raise CliError(2, str(exc)) from exc
            failures[target] = str(exc)
    if failures:
        detail = "\n".join(f"{k} blocked: {v}" for k, v in failures.items())
        if len(failures) == len(targets):
            raise CliError(2, detail)
        raise CliError(5, "partial: " + detail)
    return 0


def _render(thesis: Path, fmt: str, keep_pdf: bool, verify: bool) -> int:
    targets = ("report", "deck") if fmt == "both" else (fmt,)
    failures: dict[str, str] = {}
    for target in targets:
        try:
            if target == "report":
                render_report.render(thesis, keep_pdf=keep_pdf, verify=verify)
            else:
                render_report.render_deck(thesis, keep_pdf=keep_pdf, verify=verify)
        except render_report.RenderError as exc:
            if len(targets) == 1:
                raise CliError(exc.code, str(exc)) from exc
            failures[target] = str(exc)
    if failures:
        detail = "\n".join(f"{k} render failed: {v}" for k, v in failures.items())
        if len(failures) == len(targets):
            raise CliError(2, detail)
        raise CliError(5, "partial: " + detail)
    return 0


def _measure(thesis: Path, artifact: str) -> int:
    import measure_report
    try:
        result = measure_report.measure(thesis, artifact=artifact)
    except measure_report.MeasureError as exc:
        raise CliError(exc.code, str(exc)) from exc
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result.get("problems"):
        raise CliError(2, "layout gate failed:\n- " + "\n- ".join(result["problems"]))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="report_cli.py", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--thesis", required=True)
        # None means "use report/report.json's declared format", which defaults
        # to report for a legacy thesis. An explicit flag overrides it.
        p.add_argument("--format", default=None, choices=FORMATS)

    pk = sub.add_parser("pack")
    common(pk)
    pk.add_argument("--limit-body", type=int, default=None)

    va = sub.add_parser("validate")
    common(va)
    va.add_argument("--artifact", default="report", choices=("report", "deck", "both"))

    asm = sub.add_parser("assemble")
    common(asm)
    asm.add_argument("--out", default=None)
    asm.add_argument("--check-only", action="store_true")

    rd = sub.add_parser("render")
    common(rd)
    rd.add_argument("--keep-pdf", action="store_true")
    rd.add_argument("--verify", action="store_true")

    me = sub.add_parser("measure")
    common(me)
    me.add_argument("--artifact", default="report", choices=("report", "deck"))

    args = ap.parse_args(argv)
    try:
        thesis = _thesis(args.thesis)
        fmt = _format(args, thesis)
        if args.cmd == "pack":
            _doc, type_def, _reg = _declaration(thesis)
            out, shash = synthesize_report.pack(thesis, body_limit=args.limit_body)
            try:
                rt.check_surfaces(thesis, type_def)
            except rt.SurfaceError as exc:
                raise CliError(2, str(exc)) from exc
            print(f"OK {out} sources_hash={shash}")
            return 0
        if args.cmd == "validate":
            return _validate(thesis, args.artifact)
        if args.cmd == "assemble":
            if args.check_only:
                return _validate(thesis, fmt)
            return _assemble(thesis, fmt, args.out)
        if args.cmd == "render":
            return _render(thesis, fmt, args.keep_pdf, args.verify)
        if args.cmd == "measure":
            return _measure(thesis, args.artifact)
        raise CliError(1, f"unknown command {args.cmd}")
    except CliError as exc:
        print(exc, file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
