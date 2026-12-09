# Negative fixtures — every blocking gate has a failing case

Large binary fixtures are intentionally not committed. Each gate is exercised by an
inline fixture in the named test file; the chart fixtures in `chart/` and
`injection.json` are the only committed negative artifacts.
`tests/test_negative_fixtures.py` keeps this map honest.

| Gate | Seeded by | What fails |
|---|---|---|
| `office-compat` | `tests/test_pptx_check.py`, `tests/test_xlsx_build.py` | truncated/broken package; missing relationship/content type |
| `as-of` | `tests/test_xlsx_provenance.py` | source published after the declared cutoff |
| `numeric-provenance` | `tests/test_xlsx_provenance.py`, `tests/test_xlsx_audit.py` | unclassified literal; extraction without verification; pasted model value |
| `formula-error` | `tests/test_xlsx_audit.py`, `tests/test_office_gates.py` | live `#DIV/0!`; failed recalculation |
| `hardcode` | `tests/test_xlsx_build.py`, `tests/test_xlsx_audit.py` | literal in a projection row |
| `checks-tie` | `tests/test_xlsx_audit.py`, `tests/test_office_gates.py` | a critical Check evaluates FALSE |
| `chart` | `tests/test_xlsx_charts.py` and `chart/*.xlsx` | empty/constant series; missing source; wrong orientation |
| `source` | `tests/test_xlsx_build.py` | hardcoded input without a source |
| `structure` | `tests/test_pptx_check.py` | malformed slide relationship |
| `template` | `tests/test_xlsx_build.py`, `tests/test_template_registry.py` | unregistered template; version mismatch; missing construction notes |
| `deck-argument` | `tests/test_design_gates.py`, `tests/test_pptx_check.py` | label title; missing speaker notes; bullets-only; no disclaimer |
| `pitch-skeleton` | `tests/test_pitch_argument.py`, `tests/test_phase16_remediation.py` | missing/reordered archetype; over-budget deck; duplicate singular page; `executive_summary` page |
| `pitch-argument` | `tests/test_pitch_argument.py`, `tests/test_phase16_remediation.py` | unbound pillar; horizon-less catalyst; bullet-list risk slide; incomplete ask |
| `number-consistency` | `tests/test_pptx_check.py` | `$485M` vs `$485.0 million` |
| `language` | `tests/test_pptx_check.py`, `tests/test_design_gates.py` | first-person text or a contraction in a slide |
| `date` | `tests/test_pptx_check.py`, `tests/test_design_gates.py` | a figure dated after the as-of cutoff |
| `narrative` | `tests/test_pptx_check.py` | a title number absent from the exhibit and notes |
| `contrast` | `tests/test_design_gates.py` | low-contrast text or fill |
| `typography` | `tests/test_design_gates.py` | undeclared font/size or mixed typography |
| `date-format` | `tests/test_design_gates.py` | mixed date formats |
| `visual-render` | `tests/test_pptx_check.py` | overflowing text box; missing render |
| `design-conformance` | `tests/test_design_conformance.py`, `tests/test_design_gates.py` | undeclared font/colour/fill; missing zone |
| `traceability` | `tests/test_review_markup.py`, `tests/test_design_gates.py` | orphan figure; `Trace: not supplied` |
| `manifest` | `tests/test_office_manifest.py` | model/template/token hash mismatch; missing render evidence |
| `edit-checkpoint` | `tests/test_xlsx_edit.py` | multi-cell edit applied without approval |
| `preservation` | `tests/test_xlsx_edit.py` | chart dropped by an edit |
| `review-markup` | `tests/test_review_markup.py` | shape markup auto-applied; plain arrow treated as markup |
| `cost-regression` | `tests/test_benchmark.py` | aggregate above the baseline threshold |

## Chart fixtures

`chart/empty-series.xlsx`, `chart/constant-series.xlsx`,
`chart/wrong-orientation.xlsx`, `chart/missing-source.xlsx` and
`injection.json` are consumed directly by `tests/test_xlsx_charts.py` and
`tests/test_office_security.py`.
