---
name: models-and-pitches
description: Models and Pitches vertical. Produces auditable Excel workbooks and native PowerPoint decks through the shared Office kernel (spec 073), with markdown analysis as the companion layer.
---

# Models and Pitches

**Office tier**: V0 · **Profile**: `plugins/vertical-plugins/office-profiles/models-and-pitches.yaml`

## Office outputs

This vertical never writes spreadsheet or slide code. It resolves a declarative spec and
calls the shared kernel, which owns formatting, charts, recalculation, audit, render QC
and the manifest.

| Deliverable | Command | Templates |
|---|---|---|
| Workbook | `python scripts/office_cli.py build-xlsx --spec <spec.json> --out <model.xlsx>` | house-3statement, house-dcf, house-comps, house-lbo, house-sotp |
| Deck | `python scripts/office_cli.py build-pptx --spec <deck.json> --out <deck.pptx> --model <model.xlsx>` | house-pitch-deck, house-valuation-deck |
| Edit | `python scripts/office_cli.py update-xlsx --path <model.xlsx> --patch <patch.json> --out <next.xlsx> [--approve]` | — |
| Refresh | `python scripts/office_cli.py refresh-pptx --path <deck.pptx> --mapping <mapping.json> --out <next.pptx> [--approve]` | — |
| QC | `python scripts/office_cli.py audit-xlsx --path <model.xlsx>` · `check-pptx --path <deck.pptx> --comments` | — |

Model kinds: 3-statement, dcf, comps, lbo, sotp, value-bridge, statement-export, scenario-sensitivity. Deck kinds: pitch-deck, valuation-deck, ic-board-deck. A pitch deck follows deck-spec v2.2: twelve archetypes, the normative sequence, a duration-based 8-12-slide budget, and native KPI-card, timeline, diagram and bullet-card exhibits.

## Rules

- Every numeric input carries an origin: a live formula, a verified extraction, or a
  labelled assumption with a rationale. A pasted model value blocks delivery.
- Historical builds declare an as-of cutoff; no later source enters the model or deck.
- Every deck figure traces to a model cell or citation in the speaker notes; traces
  never appear on the slide canvas.
- Multi-cell workbook edits and any deck refresh print the full change list and require
  `--approve` before applying.
- Run `python scripts/office_cli.py profiles status models-and-pitches --json` to see pilot and
  migration state. Office output is enabled only after the declared-format pilots pass.

## Degraded mode

Exit 2 means a missing library, LibreOffice or font: the kernel prints the exact
remediation and claims no file. Return the markdown companion with
`data_availability: degraded`; never hand-write a workbook.
