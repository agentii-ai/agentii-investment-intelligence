# Office acceptance — spec 073

**Date**: 2026-11-26 · **Revised**: 2026-12-05 (Phase 16 pitch grammar and analyze remediation) · **Branch**: `main` · **Harness**: macOS 14.6.1, Microsoft Office 16.95.1 (Excel/PowerPoint/Word), LibreOffice 26.8 headless

**Office-launch attempt (2026-11-26).** Microsoft Office 16.95.1 is installed. Every GUI app
launched from this session is suspended at exec (process state `T`) and only runs after
`SIGCONT`. Excel and PowerPoint now open generated files; both still reject AppleScript
(`-600 procNotFound`), so interactive edits and PowerPoint export cannot be automated from
this session. PowerPoint initially stopped on a modal Microsoft 365 first-run welcome
(“一切已就绪”); setting the setup/first-run completion keys (`kSubUIAppCompletedFirstRunSetup`,
`kSubUIAppCompletedFirstRunSetup1507`, `FirstRunCompleted`, `MacFirstRunCompleted`) let all
five pilot decks open. A reader must not mistake the open/no-repair and Checks-sheet evidence
below for full interactive Office acceptance.

**Excel repair-prompt defects found and fixed (2026-11-26).** Excel 16.95.1 repeatedly
warned that generated `.xlsx` files had a problem and offered to repair them. Three invalid
OOXML constructs caused it:

1. Check cells carried the pseudo number format `BOOLEAN` (`formatCode="BOOLEAN"`); Excel
   repairs the workbook. Check cells now use General and still display `TRUE`/`FALSE`.
2. Chart series colours were written as 8-digit ARGB (`FFDCAF3E`) inside DrawingML
   `<a:srgbClr>`, which requires `RRGGBB`. Charts now write 6-digit RGB.
3. Pinned chart axis ids left `crossAx` pointing at the old default ids (`100`/`10`), which
   no longer exist. Axis ids and `crossAx` are now updated together; combo charts share the
   category axis and keep a separate secondary value axis.

A fourth defect was found during the same Excel review but does not trigger repair: every
generated chart reused its value range as categories, so a yearly revenue chart showed
420/500/540 on the category axis instead of FY2024/FY2025/FY2026E. Categories now default
to the label column on the series' rows (A2:A4 in the model sheets), including
pie/doughnut charts; an explicit `categories` range still wins.

Regression tests: `tests/test_xlsx_build.py::test_workbook_has_no_excel_repair_number_format`,
`tests/test_xlsx_charts.py::test_chart_categories_default_to_the_label_column` and
`tests/test_xlsx_charts.py::test_pinned_axis_ids_and_cross_references_are_consistent`.
Before the fix, `ACME_3-statement.xlsx`, its cache-stripped copy and a colour-only chart
variant each opened behind the repair warning. After the fix, all 11 workbook fixtures
(3-statement, DCF, comps, LBO, SOTP, statement export, scenario, BI KPI, bio-pharm catalyst,
equity earnings, industry peer) and all 10 active workbook templates open in Excel
16.95.1 with **no repair window** (checked at the window-server level, one process per
file).

| Check | Excel | PowerPoint | Evidence |
|---|---|---|---|
| Opens without repair | **PASS (11/11 models, 10/10 active templates, automated open check)**; interactive save/edit not run | **PASS (5/5 decks, automated open check)**; native edit not run | Excel 16.95.1 window check on the 11 generated models and 10 active workbook templates; PowerPoint 16.95.1 window check on the five 12-slide pilot decks; `openpyxl`/`python-pptx` reopen; ZIP `testzip()`; relationship-target validation |
| Formula recalculation | **PASS on load (3-statement and DCF Checks: Expected TRUE/Actual TRUE/Status PASS, Overall PASS)**; an input-changed copy (`Inputs!B2` 500→600) also stayed PASS; manual Excel edit not run | n/a | Excel 16.95.1 opened the delivered and edited workbooks with `fullCalcOnLoad` and displayed calculated Checks; LibreOffice recalc copy: 0 formula errors, every critical Check PASS, `not_computed` empty |
| Native chart edit | not run (chart parts are native) | not run (deck charts are native) | Real `xl/charts/chart*.xml` and PPTX chart parts with range-bound series; rebuild is byte-identical (axis ids and `crossAx` pinned) |
| Native table/object edit | not run | not run | 4 native PPTX tables and 1 native chart reopen through `python-pptx`; a model change syncs through text runs |
| Speaker notes read | n/a | not run | Every notes slide is read; content slides carry `Trace:` blocks and no trace text on the canvas |
| External links not fetched | not run | not run | Audit lists external-link parts and never opens them; kernel imports no HTTP client |
| Macros not executed | not run | n/a | `.xlsm` edits preserve `xl/vbaProject.bin` byte-for-byte; no macro is executed |

**Analysis-remediation rebuild (2026-11-26).** The CLI rebuilt `ACME_3-statement.xlsx`,
`ACME_DCF.xlsx` and `ACME_pitch.pptx` from the fixtures in a clean workspace. The DCF audit
returned 0 critical/important/minor findings, `check-pptx` returned 0 issues, all three
manifests verified, and Excel/PowerPoint opened all three with no repair window. The chart
category axis reads `'Charts'!$A$2:$A$4`; the styles carry no `BOOLEAN` pseudo-format. New
manifests are version 1.1 and record the build environment (`openpyxl 3.1.5`, `python-pptx
1.0.2`, LibreOffice 26.8, Python 3.14.6) for FR-135 reproducibility; 1.0 remains the legacy
manifest form.

**2026-11-27 note.** The tracked pilot decks above are the 2026-11-26 snapshots. The
`equity-research-core` plan's first-person wording was neutralized on 2026-11-27 so the now-blocking
`language` gate passes; a current re-check of the old pilot snapshot would report that historical
finding. The 2026-11-27 suite rebuild (`/tmp/office-073-suite-2026-11-27`) is the current artifact.

## Visual review checklist (SC-012)

When a PowerPoint reference render set is available, the reviewer records this checklist for
each slide against the kit render:

- no clipped or overlapping text; no text outside its placeholder;
- no shape, table or chart outside the slide canvas;
- every required zone present (title, exhibit, source footer, page number; cover/disclaimer
  anatomy where applicable);
- no blank chart or table that should carry data;
- one action title, one exhibit and a source line on every content slide.

A slide with any item failing is a gross layout defect. The record names the reviewer, date,
deck hash and per-slide result. Until that record exists, SC-012 remains `not_run`.

## Automated evidence

Gate records live in `tests/fixtures/office/gates/`: `gate-x-workbook.json`,
`gate-x-charts.json`, `gate-x-edit.json`, `gate-d-deck.json`, `gate-q-refresh.json`,
`gate-q3-review-sync.json`, `gate-v-verticals.json`, `gate-x-perf.json`,
`gate-o-parity.json` (real 072 HTML vs 073 PPTX renders: median 0.915 against the
0.90 cross-format floor; SC-026 side-by-side review evidence),
`gate-s-pitch.json` (2026-12-04 pitch grammar: deck-spec v2.1, `pitch-10min.json`
14 slides / 12 counted / 3 pillars / 1 catalyst, `pitch-skeleton` and
`pitch-argument` pass, pitch rubric scored; SC-041/042 evidence; the value-bridge
fixture ties its contributions in `tests/test_workbook_templates.py`; SC-043).
`benchmarks/073/results/` (regenerated 2026-12-07): the full 131-task reference
sweep scores the 12 pitch decks with `pitch-skeleton`, `pitch-argument` and
`pitch-rubric` — 1,324 reference checks, all pass; still `run_type:
reference_only` and SC-024 `not_run` (SC-023 coverage evidence).

**Phase 17 evidence (2026-12-07).** The automated deck evidence now includes the
archetype rendering path: `tests/test_phase17_remediation.py` builds `pitch-10min.json`
and asserts native `exhibit:kpi_cards` on the company snapshot, `exhibit:timeline` on
the catalyst page, `block:bullet_cards` on the pillars, the ask strip on returns_ask,
the consensus callout, the valuation method label and assumption footnote, the 12-word
pitch title gate, the `scored`/`incomplete` rubric semantics, the real `template` /
`manifest` / `office-compat` evaluators, named-range binding resolution and the
regenerated `house-value-bridge.xlsx` (three checks + native chart). A deck with a
declared `image_exception` inserts the declared picture; a `combo` chart is refused
rather than silently mapped. `gate-s-pitch.json` is regenerated by
`tests/test_office_golden.py` against the v2.2 fixture. This is automated verification;
it does not replace the PowerPoint interactive/render evidence that remains `not_run`.
