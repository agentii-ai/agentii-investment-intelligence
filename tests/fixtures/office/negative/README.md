# Negative fixtures — every blocking gate has one

Each fixture below is consumed by a test that asserts the named gate **fails**.
A gate without a failing fixture is not considered implemented (FR-053/FR-103).

| Gate | Fixture | What it seeds |
|---|---|---|
| `office-compat` | `broken-package.xlsx` | truncated ZIP / missing `[Content_Types].xml` |
| `as-of` | `as-of-leak.json` | source published after the declared cutoff |
| `numeric-provenance` | `pasted-model-value.json` | unclassified literal in a model cell |
| `formula-error` | `formula-error.json` | recalc with a `#DIV/0!` |
| `hardcode` | `hardcode-projection.json` | literal in a projection row |
| `checks-tie` | `checks-fail.json` | a critical Check evaluates FALSE |
| `chart` | `chart/empty-series.json`, `chart/missing-source.json` | empty series; chart without source |
| `source` | `source-orphan.json` | hardcoded input without a source |
| `structure` | `malformed-deck.pptx` | broken slide relationship |
| `template` | `template-unregistered.json`, `template-no-notes.json` | unknown template; missing construction notes |
| `deck-argument` | `deck-label-title.json`, `deck-bullets-only.json`, `deck-missing-disclaimer.json` | label title; bullets-only; no disclaimer |
| `number-consistency` | `deck-number-variants.json` | `$485M` vs `$485.0 million` |
| `visual-render` | `deck-overflow.json` | overflowing text box |
| `design-conformance` | `deck-undeclared-style.json` | font/colour outside the token set |
| `traceability` | `deck-orphan-figure.json`, `deck-trace-on-canvas.json` | figure with no binding; trace printed on the slide |
| `manifest` | `manifest-stale.json` | model hash no longer matches |
| `edit-checkpoint` | `edit-unapproved.json` | multi-cell edit applied without approval |
| `preservation` | `edit-dropped-chart.json` | chart dropped by an edit |
| `review-markup` | `review-auto-applied.json` | shape markup applied without confirmation (advisory) |
| `cost-regression` | `benchmark-cost-regression.json` | aggregate above the baseline threshold |
