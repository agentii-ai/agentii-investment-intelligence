# Contract — Office gates (073)

**Status**: normative · **Spec**: FR-009, FR-029, FR-044, FR-053, FR-058, FR-078, FR-081–FR-082, FR-085, FR-091, FR-099, FR-103–FR-105, FR-140, FR-142, FR-146, FR-153 · **Runner**: `scripts/office/office_gates.py`

Gates run in a declared order. Each gate result is recorded in the manifest. A gate names the failing cell/slide and the fix. **Blocking** gates stop delivery; **advisory** gates produce warnings and are named in the summary. Every blocking gate has a negative fixture (spec FR-053/103; 072 precedent).

## Gate catalogue

| Gate id | Applies to | Blocking | What it checks | Evidence |
|---|---|---|---|---|
| `office-compat` | xlsx, pptx | Yes | File opens/saves without repair; extension/structure; no orphan content types | `validate.py`, LibreOffice open, PowerPoint acceptance |
| `as-of` | xlsx, benchmark | Yes (historical builds/runs) | Every source has a publication date; no source after the declared cutoff enters the model or run; rejected sources are named | source register + manifest |
| `numeric-provenance` | xlsx | Yes | Every numeric cell is a formula, a verified extraction or a labelled assumption; no pasted model value; no unclassified number | workbook spec + audit |
| `formula-error` | xlsx | Yes | Zero live formula errors after LibreOffice recalc; `not_computed` surfaced | recalc JSON |
| `hardcode` | xlsx | Yes | No literal in projection/margin/PV/terminal/sensitivity; inputs on Inputs/assumptions sheet | workbook spec + audit |
| `checks-tie` | xlsx | Yes | Every critical Checks tie TRUE, overall status PASS | Checks sheet |
| `chart` | xlsx | Yes (blocking when a chart is present and invalid) | Range-bound, title/units/source, non-empty/non-constant, orientation, latest period, token palette | chart spec + chart XML |
| `source` | xlsx, pptx | Yes | Every hardcoded input and deck figure has a source/model binding; no orphan number | source register + bindings |
| `structure` | xlsx, pptx | Yes | Sheet/slide required zones; package schema/relationships/content types/charts/slide XML | structural validator |
| `template` | xlsx, pptx | Yes | Template registered, versioned, token-conformant; no unregistered template. For xlsx, the model template carries wiring rationale and the workbook carries its construction notes | template registry + cover |
| `deck-argument` | pptx | Yes | One message per slide; action title ≤20 words; ≥1 exhibit; section conclusions; exec summary/pillars; disclaimer final; speaker notes cover content slides | deck spec + gate |
| `pitch-skeleton` | pptx (pitch-deck) | Yes | Every content slide carries a normative `archetype`; cover/divider/appendix/disclaimer carry `kind` only; required archetypes present in the normative order; counted slides within `slide_budget` (8–12 per ten minutes, appendix/disclaimer excluded) | deck spec v2.1 + manifest |
| `pitch-argument` | pptx (pitch-deck) | Yes (structure) | 3–6 pillars each with an evidence reference that exactly matches a declared slide citation or a declared binding/table/chart id; 1–3 catalysts each with an observable event and a near/medium/long horizon; `risk_rebuttal` two-column concession–rebuttal with 1–2 risks, declared as `table_ids` or a `content_blocks` table block; `returns_ask` with target price, upside, time horizon and action | deck spec v2.1/v2.2 |
| `pitch-rubric` | pptx (pitch-deck) | Advisory | Records `thesis_clarity`, `evidence_quality`, `catalyst_specificity`, `valuation_rigor` and `risk_handling` (plus optional `falsification`) in the QC report and manifest; a below-floor score warns and does not block | QC report + manifest |
| `number-consistency` | pptx | Yes | Number variants across text/tables/chart data/labels/footnotes/source/notes; derived metrics | QC report |
| `visual-render` | pptx | Yes | Every slide rendered and inspected; overflow/overlap/contrast/missing footer; when a reference render is supplied, median slide similarity ≥0.95 (SC-012) | render + visual review |
| `design-conformance` | pptx | Yes | Every colour/font/size maps to a token at 4/3; required zones; side-by-side against 072 after normalization; no undeclared style | token map + render compare |
| `traceability` | xlsx, pptx | Yes | Every deck figure binds to a model cell/named range or citation; no orphan; a model ref must resolve in the supplied workbook at build time; a citation ref must resolve to a declared slide citation or citation binding (and a citation-only deck does not require a workbook); the workbook carries Sources/Audit sheets and the model map; every slide's trace is in its speaker notes and not on the canvas | trace report + notes |
| `manifest` | xlsx, pptx | Yes | Manifest schema valid; payload validates against the profile's required gate set; hashes current; no stale source/model/template/token/profile | manifest verifier |
| `preservation` | xlsx (edit) | Yes | Reopen succeeds; untouched features preserved; dropped list approved | preservation receipt |
| `edit-checkpoint` | xlsx (edit) | Yes (multi-cell/formula/scenario) | Complete change list before applying; approval recorded; applied atomically; single-cell corrections report old/new | change list + manifest |
| `review-markup` | xlsx, pptx (review) | Advisory | Native comments resolve; shape-level markups are located and surfaced for confirmation; no shape-derived change applied without confirmation | review report |
| `benchmark` | benchmark run | Advisory (reported) | Suite/task schema; as-of cutoff per task; reference answer 100% on checks; score/cost/cache-hit/turns/time recorded | benchmark runner |
| `cost-regression` | benchmark run | Blocking after a baseline exists | Aggregate cost, cache-hit rate and turns compared with the declared baseline and threshold; `no_baseline` on the first run | benchmark report |

## Required gate sets by manifest profile

The `manifest` gate validates the payload before the manifest is written. The required set follows the manifest's explicit `gate_profile`; a gate the operation cannot evaluate is not invented. A legacy manifest without `gate_profile` is treated as `build`. A profile whose declared artifact type does not match `artifact.type` is invalid and cannot select a weaker set.

| `gate_profile` | Artifact | Required gates |
|---|---|---|
| `build` | xlsx | `as-of`, `structure`, `numeric-provenance`, `formula-error`, `hardcode`, `checks-tie`, `source`, `template`, `manifest`, `office-compat` |
| `build` | pptx | `structure`, `deck-argument`, `source`, `template`, `design-conformance`, `visual-render`, `number-consistency`, `traceability`, `manifest`, `office-compat`; v2.1/v2.2 pitch decks add `pitch-skeleton`, `pitch-argument`, `pitch-rubric` |
| `workbook-edit` | xlsx only | `edit-checkpoint`, `preservation`, `formula-error`, `structure`, `office-compat`, `manifest` |
| `analyst-supplied` | xlsx only | `structure`, `office-compat`, `template`, `formula-error`, `manifest` |
| `deck-refresh` | pptx only | the pptx build set above |

A manifest with a build profile that omits a required gate, an edit/adoption/refresh manifest that claims a build gate it did not evaluate, or a profile/artifact type mismatch fails the `manifest` gate and is not written.

## Artifact sequences

### Workbook build

1. `as-of` (historical builds; sources after the cutoff fail)
2. `structure` (spec/template/schema)
3. `numeric-provenance` (after the cells are populated)
4. `formula-error` (after recalc)
5. `hardcode`
6. `checks-tie`
7. `chart` (if charts present)
8. `source`
9. `template` (wiring rationale and construction notes)
10. `manifest`
11. `office-compat` (final open/save and acceptance)

A failure at 1–9 blocks; the manifest records the failed gate and the artifact is quarantined.

### Workbook edit

1. `edit-checkpoint` (classify edit; plan/approve when multi-cell/formula/scenario)
2. `preservation` (feature inventory)
3. `numeric-provenance`
4. `formula-error`
5. `hardcode`
6. `checks-tie`
7. `chart`
8. `source`
9. `template` (wiring unchanged or version-bumped)
10. `manifest`
11. `office-compat`

### Deck build

1. `structure` (spec/package)
2. `deck-argument`
3. `pitch-skeleton` (pitch-deck only; archetype, sequence, budget)
4. `pitch-argument` (pitch-deck only; pillars, catalysts, risk, ask)
5. `source` (bindings/footers)
6. `template`
7. `design-conformance`
8. `visual-render`
9. `number-consistency`
10. `traceability`
11. `pitch-rubric` (pitch-deck only; advisory)
12. `manifest`
13. `office-compat` (PowerPoint acceptance)

### Deck refresh / sync

1. `manifest` (current hash)
2. `number-consistency` (change list)
3. `traceability` (bindings)
4. `design-conformance` (formatting preserved)
5. `visual-render`
6. `manifest` (applied change set)

## Failure semantics

- A **blocking** failure returns exit 4, names the gate, the cell/slide and the fix, and writes no file at the delivery path.
- A **warning** is recorded in the manifest and the companion summary; it does not block unless a spec FR says so.
- A `not_run` gate is never reported as a pass. If recalc/render is unavailable, the artifact is marked unverified.
- A gate that cannot evaluate its input (missing binding, missing template, malformed spec) fails closed, not open.
- The manifest records every gate's status; a delivered artifact must show `pass` for every blocking gate and no `not_run` on a required one.

## Negative fixtures

Every blocking gate has a named fixture in `tests/fixtures/office/negative/`:
- `formula-error`: a `#DIV/0!`; `hardcode`: a literal projection; `checks-tie`: a failed BS balance;
- `chart`: an empty series and a missing source; `source`: a hardcoded input without a source;
- `as-of`: a source published after the cutoff; `numeric-provenance`: a pasted model value and an unclassified number;
- `edit-checkpoint`: a multi-cell edit applied without an approved change list; `review-markup`: a shape markup auto-applied;
- `template`: a template missing wiring rationale or a workbook missing construction notes;
- `structure`: a malformed PPTX relationship; `template`: an unregistered template;
- `deck-argument`: a label title, a bullets-only slide, a missing divider conclusion;
- `number-consistency`: a seeded `$485M` vs `$485.0 million` deck;
- `visual-render`: an overflowing text box; `design-conformance`: an undeclared font/colour;
- `traceability`: a deck figure with no binding, and a slide whose trace is missing from its notes; `manifest`: a stale model hash;
- `pitch-skeleton`: a reordered archetype sequence and an over-budget deck; `pitch-argument`: an unbound pillar, a horizon-less catalyst, a bullet-list risk slide and an incomplete ask;
- `value-bridge-tie`: a value-bridge whose declared contributions do not sum to the target (a `checks-tie` variant);
- `cost-regression`: a benchmark aggregate above the baseline threshold (after a baseline exists);
- `preservation`: a dropped chart or a failed reopen.
