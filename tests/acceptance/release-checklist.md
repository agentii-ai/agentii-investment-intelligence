# Spec 073 release checklist

**Date**: 2026-11-23 · **Branch**: `main` (no feature branch) · **Kernel**: 1.0.0

## Phase exit criteria

| Phase | Criterion | Status | Evidence |
|---|---|---|---|
| Setup | dependencies, directories, CLI skeleton, contract tests | PASS | `tests/foundation-report.md`; 6 schemas byte-identical |
| Foundational | paths, deps, manifest, metrics, gates, templates, profiles | PASS | `test_office_*`, `test_metrics`, `test_template_registry` |
| US0a | 14/14 profiles; V0/V1 declared formats and scenarios; registry | PASS | `office_cli.py profiles validate` → 14/14 |
| US1 | auditable workbook: formulas, Checks, Sources/Audit, as-of, manifest | PASS | `gate-x-workbook.json`; 7 model fixtures |
| US2 | native charts + figures | PASS | `gate-x-charts.json`; 6 charts in the DCF fixture |
| US3 | index/edit/preserve with checkpoint | PASS | `gate-x-edit.json`; charts/names/macros preserved |
| US4 | native deck, 072 tokens at 4/3, design gate | PASS | `gate-d-deck.json`; 12 slides, 5 content, 4 tables, 1 chart |
| US5 | refresh/QC, every scale variant, atomic apply | PASS | `gate-q-refresh.json` |
| US6 | comments/markups, trace report, model sync | PASS | `gate-q3-review-sync.json` |
| US0b | 11 pilots pass; 6 verticals enabled; V2/V3 migration paths | PASS | `gate-v-verticals.json` |
| Benchmark | 119 tasks (58 PE / 61 IC), 5 rooms, 2 templates, rubric, reference 100% | PASS | `benchmarks/073/results/gate-b.json`; `report.md` |
| Polish | security, perf, contracts, packaging, quickstart, acceptance, licence | PASS | this directory; `tests/test_office_*` |

## Release gates

- [x] `python scripts/check.py` — 0 issues (44 sections, non-trivial surface)
- [x] Full `pytest` suite — `1212 passed, 16 skipped, 16 xfailed`, with one environmental failure: spec 072's Chrome cover measurement timed out after a 24-minute run and passes alone (5.1 s). No spec 073 failure.
- [x] Contract mirror: six schemas byte-identical to `specs/073-financial-xlsx-pptx/contracts/`
- [x] Packaging mirrors: `3-statement`, `dcf`, `comps`, `lbo`, `xlsx-financials`, `pitch-deck`, `earnings-preview` → 0 stale
- [x] No stale artifact delivered as current: `manifest verify` exits 7 on a changed model/template/token
- [x] Degraded modes: exit 2 with exact remediation; no file claimed
- [x] Licence boundary: no GPL/AGPL/EUPL/unlicensed code in the MIT core; PyMuPDF is test-only
- [x] Branch is `main`; the implementation is committed locally (`ef4fe47`, `661d851`) and not pushed

## Skill registry note

`skill-registry.yaml` is generated from on-disk `skills/agentii/<name>/` directories and is
bijective with them (Check 30). Spec 073 adds a kit-level kernel, not new skills, so the
registry is unchanged by design; the Office commands, profiles and benchmark are documented
in `README.md` and `QUICKSTART.md`. Adding kernel commands as registry skills would break the
bijection and is rejected by Check 30.

## Acceptance note

Microsoft Office is not installed on this machine. Excel/PowerPoint acceptance is recorded
as **not run** in `office-acceptance.md`; LibreOffice recalc/render, structural validation
and programmatic reopen provide the automated evidence. No artifact is claimed to have been
opened in Excel or PowerPoint.

## Post-analysis fixes (2026-11-23)

Applied after the deep analysis pass, each driven by a failing test:

| Finding | Fix | Test |
|---|---|---|
| C1 missing design artifacts | restored `research.md`, `data-model.md`, `quickstart.md` to the feature directory; quickstart now records the post-pilot enablement | `test_contracts.py::test_required_design_artifact_is_present` |
| H1 wrong token hash | workbook manifests hash `templates/design-tokens.json`; the token path is in the manifest sidecar so `manifest verify` detects a token change | `test_xlsx_build.py::test_manifest_records_the_real_token_hash_and_profile`, `test_token_change_makes_the_workbook_stale` |
| H2 dangling render evidence | deck render PDF/PNGs persist in `<deck>.render/` before the manifest is sealed | `test_pptx_build.py::test_render_evidence_persists_beside_the_deck` |
| H3 token version in tasks | T084 now says v1.2.0 | task review |
| H4 vertical task paths | T151–T158 point at `OFFICE.md` + per-skill `SKILL.md`; all seven Office-building skills route through the kernel | `test_office_profiles.py::test_no_office_formatting_code_in_vertical_skills` |
| M1 benchmark categories | category inferred from `pe-`/`ic-` task ids; report gains a time column | `test_benchmark.py::test_category_scores_use_pe_and_ic` |
| M2 hardcoded profile | workbook/deck manifests record the template's vertical | `test_pptx_build.py::test_manifest_profile_is_the_template_vertical` |
| M3 false “unsupported” | drawings are unsupported only when a real shape element exists; images/charts are supported | `test_xlsx_index.py::test_charts_are_supported_not_unsupported`, `test_text_boxes_and_shapes_are_reported_as_unsupported` |
| M4 receipt gaps | preservation receipt covers conditional formats, validations and merged ranges | `test_xlsx_edit.py::test_receipt_covers_conditional_formats_and_validations` |
| M5 dead check API | removed the broken `run_named_checks` dispatcher | benchmark suite |
| M6 plan drift | plan tree/ownership adds `model_values.py`, `recalc_adapter.py`, `render.py`, `design_parity.py` | plan review |

**Model→deck handoff** (surfaced by the skill integration test): the delivered workbook keeps deterministic openpyxl charts; `xlsx_cached.py` now injects the LibreOffice-computed values into that package and sets `fullCalcOnLoad`, so a deck chart or sync reads a just-built model directly. A bounded `<model>.values.json` sidecar remains the fallback when a formula has no computed value. Covered by `test_skill_office_integration.py::test_pitch_deck_skill_builds_from_a_just_built_model`.

**Skill integration evidence**: 12 CLI tests invoke the kernel exactly as the skills do — 3-statement, DCF, comps, LBO, SOTP, statement-export, scenario-sensitivity, audit, update, pitch deck from a just-built model, refresh, and check-with-comments.

SC-001 remains **not verified**: no Microsoft Excel/PowerPoint on this machine; the LibreOffice/structural evidence and the explicit “not run” record stand.

## Second deep-pass fixes (2026-11-23)

| Finding | Fix | Test |
|---|---|---|
| H1 audit blind on uncached workbooks | `audit-xlsx` recalculates a temporary copy when formula cells have no cache; failed Checks are read from the recalculated copy; the source hash is unchanged; `RECALC_UNAVAILABLE` is an explicit finding | `test_xlsx_audit.py::test_audit_recalculates_an_uncached_workbook`, `test_audit_reads_failed_checks_after_recalc`, `test_audit_source_hash_unchanged_after_recalc_audit` |
| H2 firm-brand decks failed QC | `check-pptx` and `refresh-pptx` select the token set recorded in the deck manifest (default vs firm) | `test_design_conformance.py::test_check_pptx_uses_firm_tokens_for_a_firm_deck` |
| H3 refresh/sync render evidence | Refresh and sync persist `<deck>.render/` and rewrite the manifest render paths; refresh updates the bindings sidecar | `test_pptx_refresh.py::test_refresh_persists_render_evidence_and_updates_manifest`, `test_sync_persists_render_evidence`, `test_refresh_updates_the_bindings_sidecar` |
| H4 profile staleness | Manifests include the profile hash and version; `manifest verify` reports `stale: ["profile"]` | `test_office_manifest.py::test_profile_change_is_stale` |
| H5 benchmark limits | Hard timeout (SIGALRM on the main thread, explicit fallback elsewhere), as-of check against the data-room cutoff and JSON fixtures, and `metrics.json` cost vs `cost_budget` | `test_benchmark.py::test_run_task_enforces_a_hard_time_limit`, `test_run_task_enforces_as_of_and_cost_budget` |
| M1 sidecar provenance | Bindings record the values-sidecar hash; a tampered sidecar is refused as stale | `test_skill_office_integration.py::test_tampered_model_values_sidecar_is_rejected` |
| M2 sync performance | One workbook open and one sidecar load per sync | `test_pptx_sync.py::test_sync_opens_the_model_once_for_all_bindings` |
| M3 chart placement | A spec without a chart/dashboard sheet gets a dedicated `Charts` sheet | `test_xlsx_charts.py::test_charts_get_a_chart_sheet_when_the_spec_has_none` |
| M4 “US” false positive | Language check no longer flags `US`/`US$` as first person | `test_pptx_check.py::test_us_is_not_first_person` |
| M5 benchmark CLI | `benchmark run --reference` and `--executor module:function` | `test_benchmark.py::test_benchmark_cli_can_run_the_reference` |
| M6 refresh/sync state | Refreshed bindings sidecar updates expected values | `test_refresh_updates_the_bindings_sidecar` |
| L1–L4 | Single ZIP read for drawings; audit tolerance honored; trace refs de-duplicated; render target collision handled | covered by the office suite |

SC-001 remains **not verified**: no Microsoft Excel/PowerPoint on this machine; the explicit “not run” record stands.

## Third deep-pass fixes (2026-11-25)

| Finding | Fix | Test |
|---|---|---|
| Delivered workbooks lacked cached formula values (FR-029) | `xlsx_cached.py` injects LibreOffice results into the delivered openpyxl package and sets `fullCalcOnLoad` | `test_xlsx_build.py::test_delivered_workbook_carries_recalculated_values` |
| Edits echoed stale dependent caches | formula caches are stripped from the verification copy before recalc, then fresh values are injected | `test_xlsx_edit.py::test_edit_recalculates_dependent_cached_values` |
| Index did not match its contract | `file_hash`, `file_metadata`, sheet index/hidden/used_range/formulas/styles/comments/charts/tables/protection and `read_budget` added | `test_xlsx_index.py::test_index_matches_the_contract_shape` |
| Structural QC counts | native tables counted from slide XML; notes exclude `_rels` | `test_pptx_build.py::test_structure_report_is_clean` |
| Text overlap passed QC | `overlap_issues()` added; divider/appendix/disclaimer layouts fixed | `test_pptx_build.py::test_no_text_shape_overlap` |
| Cover message dropped | rendered as the cover lede; titles left-aligned | `test_pptx_build.py::test_cover_renders_the_slide_message_as_the_lede` |
| Finance tables could not mix currency and percent rows | optional `row_number_formats` in the deck schema and builder | `test_pptx_build.py::test_table_row_formats_override_column_formats` |
| Unresolved model traces passed build | build-time trace resolution fails `traceability`; traces are deduplicated | `test_pptx_build.py::test_missing_model_trace_fails_the_build`, `test_notes_traces_are_deduplicated` |
| Sync refused a rebuilt model | sidecar change on a changed model plans; tampering on an unchanged model is refused | `test_pptx_sync.py::test_plan_sync_accepts_a_rebuilt_model_with_a_new_sidecar`, `test_skill_office_integration.py::test_tampered_model_values_sidecar_is_rejected` |
| int/float false positives | numeric equality by value | `test_pptx_sync.py::test_plan_sync_treats_int_and_float_as_equal` |
| Native chart data not synced | chart shapes carry the chart id; sync replaces native chart series | `test_pptx_sync.py::test_sync_updates_native_chart_series` |
| Binding pointed at the wrong year | `b-rev` targets `Deck Data!B4` (FY2026E), matching the displayed 540 | office suite |
| SC-013 under-tested | 10 distinct scale/precision pairs, all detected | `test_pptx_check.py::test_sc013_detects_ten_seeded_inconsistencies` |
| SC-012 had no fidelity metric | `render_similarity.py` + `check-pptx --reference-render-dir` (median ≥0.95) | `test_render_similarity.py` |
| Benchmark aggregate could not find reference scorecards | score discovery is recursive | `test_benchmark.py::test_score_finds_scorecards_in_the_reference_subdirectory` |
| Quickstart commands were not runnable | actual fixture paths, template ids and workspace-relative outputs; all commands executed end to end | quickstart run 2026-11-25 |

PowerPoint-side SC-001/SC-011/SC-012 acceptance remains **not run**; the automated substitute is LibreOffice render + structural validation + programmatic reopen.
