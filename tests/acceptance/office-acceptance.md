# Office acceptance — spec 073

**Date**: 2026-11-25 · **Branch**: `main` · **Harness**: macOS, LibreOffice 26.8 headless

Microsoft Office is not installed on this machine. Per the spec's acceptance contract,
Excel/PowerPoint acceptance is recorded as **not run**, and the automated evidence below
stands in for it. A reader must not mistake LibreOffice verification for Excel acceptance.

| Check | Excel | PowerPoint | Evidence |
|---|---|---|---|
| Opens without repair | not run (no Excel) | not run (no PowerPoint) | `openpyxl`/`python-pptx` reopen; ZIP `testzip()`; relationship-target validation for the 6 workbook pilots and the five 12-slide pilot decks |
| Formula recalculation | not run (no Excel) | n/a | LibreOffice recalc copy: 0 formula errors, every critical Check PASS, `not_computed` empty |
| Native chart edit | not run | n/a | Real `xl/charts/chart*.xml` with range-bound `<numRef>` series; rebuild is byte-identical (axis ids pinned) |
| Native table/object edit | not run | not run | 4 native PPTX tables and 1 native chart reopen through `python-pptx`; a model change syncs through text runs |
| Speaker notes read | n/a | not run | Every notes slide is read; content slides carry `Trace:` blocks and no trace text on the canvas |
| External links not fetched | not run | not run | Audit lists external-link parts and never opens them; kernel imports no HTTP client |
| Macros not executed | not run | n/a | `.xlsm` edits preserve `xl/vbaProject.bin` byte-for-byte; no macro is executed |

## Automated evidence

Gate records live in `tests/fixtures/office/gates/`: `gate-x-workbook.json`,
`gate-x-charts.json`, `gate-x-edit.json`, `gate-d-deck.json`, `gate-q-refresh.json`,
`gate-q3-review-sync.json`, `gate-v-verticals.json`, `gate-x-perf.json`,
`gate-o-parity.json` (real 072 HTML vs 073 PPTX renders: median 0.915 against the
0.90 cross-format floor; SC-026 side-by-side review evidence).
