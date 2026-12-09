#!/usr/bin/env python3
"""Deterministic Office CLI for spec 073 (contract: contracts/office-cli.md).

Skills own narrative and analytical judgment; this CLI owns build, read, recalc,
audit, render, check, refresh, sync, profiles, manifests and benchmark execution.
Every command fails loudly and writes only under the workspace.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Make `scripts/` importable when invoked as `python scripts/office_cli.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from office.paths import (  # noqa: E402
    DependencyError,
    GateError,
    OfficeError,
    PartialError,
    QuarantineError,
    RecalcError,
    StaleError,
    UsageError,
    resolve_workspace_path,
    workspace_root,
)

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_DEPENDENCY = 2
EXIT_RECALC = 3
EXIT_GATE = 4
EXIT_PARTIAL = 5
EXIT_QUARANTINE = 6
EXIT_STALE = 7

EXIT_CODES = {
    "ok": EXIT_OK,
    "usage": EXIT_USAGE,
    "dependency": EXIT_DEPENDENCY,
    "recalc": EXIT_RECALC,
    "gate": EXIT_GATE,
    "partial": EXIT_PARTIAL,
    "quarantine": EXIT_QUARANTINE,
    "stale": EXIT_STALE,
}

JSON_FLAG = ["--json"]


def _emit(payload: dict | str, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=False, default=str))
    elif isinstance(payload, str):
        print(payload)
    else:
        summary = payload.get("summary") or payload.get("message") or payload.get("status") or "ok"
        print(summary)
        for key, value in payload.items():
            if key in {"summary", "message", "status"}:
                continue
            if isinstance(value, (str, int, float, bool)) or value is None:
                print(f"  {key}: {value}")


def route_request(request: str) -> dict:
    """Route a deliverable request to 072 (PDF) or 073 (editable Office).

    There is no silent default. "Deck" and "slides" are inherently ambiguous
    between 072's rendered PDF deck and 073's editable PPTX deck, so they require
    an explicit qualifier ("editable", "pptx", "pdf", "report"). FR-004.
    """
    text = request.lower()
    office_tokens = ("xlsx", "excel", "workbook", "model", "pptx", "powerpoint", "editable")
    pdf_tokens = ("pdf", "html", "print")
    deck_tokens = ("deck", "slide", "slides", "presentation")
    office = any(token in text for token in office_tokens)
    pdf = any(token in text for token in pdf_tokens)
    deck = any(token in text for token in deck_tokens)
    report = "report" in text
    if office and not pdf:
        workbook = any(token in text for token in ("xlsx", "excel", "workbook", "model"))
        return {"route": "073", "formats": ["xlsx"] if workbook else ["pptx"], "confirm": False}
    if pdf and not office:
        return {"route": "072", "formats": ["pdf"], "confirm": False}
    if report and not deck and not office:
        return {"route": "072", "formats": ["pdf"], "confirm": False}
    return {
        "route": None,
        "formats": [],
        "confirm": True,
        "message": "Ambiguous deliverable: editable Office (073) or rendered PDF (072)?",
    }


# --------------------------------------------------------------------------
# Command handlers


def cmd_deps(args) -> dict:
    from office.deps import probe

    report = probe()
    return {"status": "ok" if report["ok"] else "missing", **report, "summary": "dependencies"}


def cmd_manifest(args) -> dict:
    from office.manifest import verify_manifest

    path = resolve_workspace_path(args.path, must_exist=True)
    result = verify_manifest(path, strict=False)
    status = "ok" if result["ok"] else ("stale" if result["stale"] else "gate")
    return {"status": status, **result, "summary": f"manifest {'ok' if result['ok'] else 'blocked'}"}


def cmd_profiles(args) -> dict:
    from office import office_profiles

    if args.action == "validate":
        result = office_profiles.validate_all()
        return {**result, "status": "ok" if result["ok"] else "gate", "summary": f"{result['profiles']}/14 profiles"}
    if args.action == "list":
        rows = office_profiles.list_profiles(args.tier)
        return {"status": "ok", "profiles": rows, "summary": f"{len(rows)} profiles"}
    if args.action == "status":
        if not args.vertical:
            raise UsageError("profiles status requires a vertical id")
        return {"status": "ok", **office_profiles.status(args.vertical), "summary": args.vertical}
    raise UsageError(f"unknown profiles action: {args.action}")


def cmd_read_xlsx(args) -> dict:
    path = resolve_workspace_path(args.path, must_exist=True)
    ranges = list(args.ranges) if args.ranges else None
    from office.xlsx_index import index_workbook

    result = index_workbook(path, ranges=ranges, max_cells=args.max_cells)
    if args.out:
        out = resolve_workspace_path(args.out)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return {"status": "ok", "summary": f"indexed {result['workbook']['sheet_count']} sheets", **result}


def cmd_build_xlsx(args) -> dict:
    spec_path = resolve_workspace_path(args.spec, must_exist=True)
    out_path = resolve_workspace_path(args.out)
    from office.xlsx_build import build_workbook

    result = build_workbook(
        spec_path=spec_path,
        out_path=out_path,
        template_ref=args.template,
        workspace=workspace_root(),
    )
    return {"status": "ok" if result.get("ok") else "gate", "summary": "workbook built", **result}


def cmd_audit_xlsx(args) -> dict:
    path = resolve_workspace_path(args.path, must_exist=True)
    from office.xlsx_audit import audit_workbook

    result = audit_workbook(path)
    if args.out:
        out = resolve_workspace_path(args.out)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return {"status": "ok" if result.get("ok") else "gate", "summary": f"{result.get('finding_count', 0)} findings", **result}


def cmd_revise(args) -> dict:
    from office.review import apply_resolution

    path = resolve_workspace_path(args.path, must_exist=True)
    resolution = resolve_workspace_path(args.resolution, must_exist=True)
    out_path = resolve_workspace_path(args.out)
    result = apply_resolution(path, resolution, out_path, approve=args.approve)
    return {"status": "ok" if result.get("ok") else "gate", "summary": "review revision", **result}


def cmd_update_xlsx(args) -> dict:
    path = resolve_workspace_path(args.path, must_exist=True)
    patch_path = resolve_workspace_path(args.patch, must_exist=True)
    out_path = resolve_workspace_path(args.out)
    from office.xlsx_edit import update_workbook

    result = update_workbook(
        path=path,
        patch_path=patch_path,
        out_path=out_path,
        plan=args.plan,
        approve=args.approve,
        in_place=args.in_place,
        expected_hash=args.expect_hash,
    )
    return {"status": "ok" if result.get("ok") else "gate", "summary": result.get("summary", "edit"), **result}


def cmd_build_pptx(args) -> dict:
    spec_path = resolve_workspace_path(args.spec, must_exist=True)
    out_path = resolve_workspace_path(args.out)
    model_path = resolve_workspace_path(args.model, must_exist=True) if args.model else None
    from office.pptx_build import build_deck

    result = build_deck(spec_path=spec_path, out_path=out_path, template_ref=args.template, model_path=model_path)
    return {"status": "ok" if result.get("ok") else "gate", "summary": "deck built", **result}


def cmd_refresh_pptx(args) -> dict:
    path = resolve_workspace_path(args.path, must_exist=True)
    mapping_path = resolve_workspace_path(args.mapping, must_exist=True)
    out_path = resolve_workspace_path(args.out)
    from office.pptx_refresh import refresh_deck

    result = refresh_deck(path=path, mapping_path=mapping_path, out_path=out_path, approve=args.approve)
    return {"status": "ok" if result.get("ok") else "gate", "summary": result.get("summary", "refresh"), **result}


def cmd_sync_pptx(args) -> dict:
    deck_path = resolve_workspace_path(args.deck, must_exist=True)
    model_path = resolve_workspace_path(args.model, must_exist=True)
    from office.pptx_refresh import sync_deck

    result = sync_deck(deck=deck_path, model=model_path, approve=args.approve)
    return {"status": "ok" if result.get("ok") else "gate", "summary": result.get("summary", "sync"), **result}


def cmd_check_pptx(args) -> dict:
    path = resolve_workspace_path(args.path, must_exist=True)
    render_dir = resolve_workspace_path(args.render_dir) if args.render_dir else None
    reference_render_dir = (
        resolve_workspace_path(args.reference_render_dir)
        if getattr(args, "reference_render_dir", None)
        else None
    )
    from office.pptx_check import check_deck

    model = resolve_workspace_path(args.model, must_exist=True) if args.model else None
    result = check_deck(
        path,
        render_dir=render_dir,
        reference_render_dir=reference_render_dir,
        pitch=bool(getattr(args, "pitch", False)),
        model=model,
    )
    if getattr(args, "comments", False):
        from office.review import review_report

        report = review_report(path)
        result["review"] = report
        result["shape_markups"] = report["shape_markups"]
    return {"status": "ok" if result.get("ok") else "gate", "summary": "deck checked", **result}


def cmd_trace(args) -> dict:
    from office.review import trace_report

    deck = resolve_workspace_path(args.deck, must_exist=True)
    model = resolve_workspace_path(args.model, must_exist=True) if args.model else None
    result = trace_report(deck, model)
    return {"status": "ok" if result["ok"] else "gate", "summary": f"{result['resolved']}/{result['bindings']} traces resolved", **result}


def cmd_render(args) -> dict:
    path = resolve_workspace_path(args.path, must_exist=True)
    out_dir = resolve_workspace_path(args.out)
    from office.render import render_artifact

    result = render_artifact(path, format=args.format, out_dir=out_dir)
    return {"status": "ok" if result.get("ok") else "recalc", "summary": f"rendered {args.format}", **result}


def cmd_benchmark(args) -> dict:
    from office.benchmark import evidence, runner, score, report

    if args.action == "validate":
        return runner.validate_suite(args.suite)
    if args.action == "run":
        if getattr(args, "reference", False):
            if getattr(args, "all", False) or not args.task:
                result = runner.run_references(args.suite, args.out)
                return {"status": "ok" if result.get("ok") else "gate", **result}
            result = runner.run_reference(args.suite, args.task, args.out)
            return {"status": "ok" if result.get("ok") else "gate", "summary": "reference run", **result}
        executor = None
        if getattr(args, "executor", None):
            import importlib

            module_name, _, function_name = args.executor.partition(":")
            if not function_name:
                raise UsageError("--executor must be module:function")
            executor = getattr(importlib.import_module(module_name), function_name)
        result = runner.run_suite(
            suite=args.suite,
            task=args.task,
            all_tasks=args.all,
            out_dir=args.out,
            executor=executor,
            score_outputs=bool(getattr(args, "score", False)),
        )
        return {"status": "ok" if result.get("ok") else "gate", "summary": "benchmark run", **result}
    if args.action == "score":
        result = score.score_results(args.results, args.out, suite=getattr(args, "suite", None))
        return {"status": "ok", **result, "summary": "scorecard"}
    if args.action == "report":
        result = report.report_results(args.results, args.out, suite=getattr(args, "suite", None))
        return {"status": "ok", **result, "summary": "benchmark report"}
    if args.action == "evidence":
        result = evidence.build(args.suite, args.results)
        return {"status": "ok", **result, "summary": "benchmark evidence"}
    raise UsageError(f"unknown benchmark action: {args.action}")


def cmd_route(args) -> dict:
    result = route_request(args.request)
    if result.get("confirm"):
        raise UsageError(result["message"])
    return {"status": "ok", **result, "summary": f"route {result['route']}"}


# --------------------------------------------------------------------------
# Parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="office_cli.py", description="Spec 073 Office kernel CLI")
    parser.add_argument("--version", action="version", version="office-kernel 1.0.0")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        child = sub.add_parser(name, help=help_text)
        child.add_argument("--json", action="store_true", help="machine-readable output")
        return child

    add("deps", "probe libraries, LibreOffice and fonts").set_defaults(func=cmd_deps)

    manifest = add("manifest", "manifest operations")
    manifest_sub = manifest.add_subparsers(dest="action", required=True)
    verify = manifest_sub.add_parser("verify")
    verify.add_argument("--path", required=True)
    verify.add_argument("--json", action="store_true")
    verify.set_defaults(func=cmd_manifest)

    read = add("read-xlsx", "produce the bounded read model")
    read.add_argument("--path", required=True)
    read.add_argument("--ranges", nargs="*")
    read.add_argument("--out")
    read.add_argument("--max-cells", type=int, default=20000)
    read.set_defaults(func=cmd_read_xlsx)

    build = add("build-xlsx", "build an auditable workbook")
    build.add_argument("--spec", required=True)
    build.add_argument("--out", required=True)
    build.add_argument("--template")
    build.add_argument("--workspace")
    build.set_defaults(func=cmd_build_xlsx)

    audit = add("audit-xlsx", "audit a workbook read-only")
    audit.add_argument("--path", required=True)
    audit.add_argument("--out")
    audit.add_argument("--annotated")
    audit.set_defaults(func=cmd_audit_xlsx)

    revise_xlsx = add("revise-xlsx", "apply an explicit review-comment resolution to a workbook")
    revise_xlsx.add_argument("--path", required=True)
    revise_xlsx.add_argument("--resolution", required=True)
    revise_xlsx.add_argument("--out", required=True)
    revise_xlsx.add_argument("--approve", action="store_true")
    revise_xlsx.set_defaults(func=cmd_revise)

    revise_pptx = add("revise-pptx", "apply an explicit review-comment resolution to a deck")
    revise_pptx.add_argument("--path", required=True)
    revise_pptx.add_argument("--resolution", required=True)
    revise_pptx.add_argument("--out", required=True)
    revise_pptx.add_argument("--approve", action="store_true")
    revise_pptx.set_defaults(func=cmd_revise)

    update = add("update-xlsx", "edit a workbook with a checkpoint")
    update.add_argument("--path", required=True)
    update.add_argument("--patch", required=True)
    update.add_argument("--out", required=True)
    update.add_argument("--plan", action="store_true")
    update.add_argument("--approve", action="store_true")
    update.add_argument("--in-place", action="store_true")
    update.add_argument("--expect-hash", help="refuse if the workbook changed since the plan (sha256:...)")
    update.set_defaults(func=cmd_update_xlsx)

    build_pptx = add("build-pptx", "build a native editable deck")
    build_pptx.add_argument("--spec", required=True)
    build_pptx.add_argument("--out", required=True)
    build_pptx.add_argument("--template")
    build_pptx.add_argument("--model")
    build_pptx.set_defaults(func=cmd_build_pptx)

    refresh = add("refresh-pptx", "refresh numbers in a deck")
    refresh.add_argument("--path", required=True)
    refresh.add_argument("--mapping", required=True)
    refresh.add_argument("--out", required=True)
    refresh.add_argument("--approve", action="store_true")
    refresh.set_defaults(func=cmd_refresh_pptx)

    sync = add("sync-pptx", "sync a deck with its model")
    sync.add_argument("--deck", required=True)
    sync.add_argument("--model", required=True)
    sync.add_argument("--approve", action="store_true")
    sync.set_defaults(func=cmd_sync_pptx)

    check = add("check-pptx", "structural and visual QC")
    check.add_argument("--path", required=True)
    check.add_argument("--render-dir")
    check.add_argument("--reference-render-dir", help="PowerPoint reference renders for SC-012 similarity")
    check.add_argument("--comments", action="store_true", help="include native comments and shape markups")
    check.add_argument("--pitch", action="store_true", help="evaluate the pitch-deck grammar and record the pitch rubric")
    check.add_argument("--model", help="workbook used to resolve model trace refs")
    check.set_defaults(func=cmd_check_pptx)

    trace = add("trace", "deck model/citation trace report")
    trace.add_argument("--deck", required=True)
    trace.add_argument("--model")
    trace.set_defaults(func=cmd_trace)

    render = add("render", "LibreOffice PDF/PNG render")
    render.add_argument("--path", required=True)
    render.add_argument("--format", choices=["pdf", "png"], required=True)
    render.add_argument("--out", required=True)
    render.set_defaults(func=cmd_render)

    profiles = add("profiles", "vertical office profiles")
    profiles_sub = profiles.add_subparsers(dest="action", required=True)
    p_validate = profiles_sub.add_parser("validate")
    p_validate.add_argument("--json", action="store_true")
    p_validate.set_defaults(func=cmd_profiles)
    p_list = profiles_sub.add_parser("list")
    p_list.add_argument("--tier", choices=["V0", "V1", "V2", "V3", "meta"])
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=cmd_profiles)
    p_status = profiles_sub.add_parser("status")
    p_status.add_argument("vertical")
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=cmd_profiles)

    benchmark = add("benchmark", "kit-owned benchmark")
    benchmark_sub = benchmark.add_subparsers(dest="action", required=True)
    b_validate = benchmark_sub.add_parser("validate")
    b_validate.add_argument("--suite", default="suite.json")
    b_validate.add_argument("--json", action="store_true")
    b_validate.set_defaults(func=cmd_benchmark)
    b_run = benchmark_sub.add_parser("run")
    b_run.add_argument("--suite", default="suite.json")
    b_run.add_argument("--task")
    b_run.add_argument("--all", action="store_true")
    b_run.add_argument("--reference", action="store_true", help="run the reference answer through objective checks")
    b_run.add_argument("--executor", help="module:function that executes one task (agent harness)")
    b_run.add_argument("--score", action="store_true", help="score executor outputs into scorecards")
    b_run.add_argument("--out", default="results")
    b_run.add_argument("--json", action="store_true")
    b_run.set_defaults(func=cmd_benchmark)
    b_score = benchmark_sub.add_parser("score")
    b_score.add_argument("--results", required=True)
    b_score.add_argument("--out", default="scorecard.json")
    b_score.add_argument("--suite", help="suite.json used to compute coverage and run type")
    b_score.add_argument("--json", action="store_true")
    b_score.set_defaults(func=cmd_benchmark)
    b_report = benchmark_sub.add_parser("report")
    b_report.add_argument("--results", required=True)
    b_report.add_argument("--out", default="report.md")
    b_report.add_argument("--suite", help="suite.json used to compute coverage and run type")
    b_report.add_argument("--json", action="store_true")
    b_report.set_defaults(func=cmd_benchmark)
    b_evidence = benchmark_sub.add_parser("evidence", help="regenerate scorecard, report, gate-b and reference-set")
    b_evidence.add_argument("--suite", default="suite.json")
    b_evidence.add_argument("--results", required=True)
    b_evidence.add_argument("--json", action="store_true")
    b_evidence.set_defaults(func=cmd_benchmark)

    route = add("route", "route a deliverable request to 072 or 073")
    route.add_argument("--request", required=True)
    route.set_defaults(func=cmd_route)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    as_json = getattr(args, "json", False)
    try:
        if getattr(args, "workspace", None):
            os.environ["AGENTII_WORKSPACE_ROOT"] = str(Path(args.workspace).resolve())
        payload = args.func(args)
        _emit(payload, as_json)
        status = payload.get("status", "ok") if isinstance(payload, dict) else "ok"
        return EXIT_CODES.get(status, EXIT_OK)
    except OfficeError as exc:
        _emit({"status": _status_for(exc), "error": str(exc)}, as_json)
        return exc.exit_code
    except FileNotFoundError as exc:
        _emit({"status": "usage", "error": str(exc)}, as_json)
        return EXIT_USAGE
    except ValueError as exc:
        _emit({"status": "usage", "error": str(exc)}, as_json)
        return EXIT_USAGE


def _status_for(exc: OfficeError) -> str:
    mapping = {
        UsageError: "usage",
        DependencyError: "dependency",
        RecalcError: "recalc",
        GateError: "gate",
        PartialError: "partial",
        QuarantineError: "quarantine",
        StaleError: "stale",
    }
    for cls, status in mapping.items():
        if isinstance(exc, cls):
            return status
    return "usage"


if __name__ == "__main__":
    sys.exit(main())
