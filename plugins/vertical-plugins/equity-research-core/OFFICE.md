---
name: equity-research-core
description: Equity Research Core vertical. Produces auditable Excel workbooks and native PowerPoint decks through the shared Office kernel (spec 073), with markdown analysis as the companion layer.
---

# Equity Research Core

**Office tier**: V1 · **Profile**: `plugins/vertical-plugins/office-profiles/equity-research-core.yaml`

## Office outputs

This vertical never writes spreadsheet or slide code. It resolves a declarative spec and
calls the shared kernel, which owns formatting, charts, recalculation, audit, render QC
and the manifest.

| Deliverable | Command | Templates |
|---|---|---|
| Workbook | `python scripts/office_cli.py build-xlsx --spec <spec.json> --out <model.xlsx>` | house-3statement, house-dcf, house-research-deck |
| Deck | `python scripts/office_cli.py build-pptx --spec <deck.json> --out <deck.pptx> --model <model.xlsx>` | house-research-deck |
| Edit | `python scripts/office_cli.py update-xlsx --path <model.xlsx> --patch <patch.json> --out <next.xlsx> [--approve]` | — |
| Refresh | `python scripts/office_cli.py refresh-pptx --path <deck.pptx> --mapping <mapping.json> --out <next.pptx> [--approve]` | — |
| QC | `python scripts/office_cli.py audit-xlsx --path <model.xlsx>` · `check-pptx --path <deck.pptx> --comments` | — |

Model kinds: 3-statement, dcf, comps, statement-export. Deck kinds: earnings-preview, valuation-deck, ic-board-deck.

## Rules

- Every numeric input carries an origin: a live formula, a verified extraction, or a
  labelled assumption with a rationale. A pasted model value blocks delivery.
- Historical builds declare an as-of cutoff; no later source enters the model or deck.
- Every deck figure traces to a model cell or citation in the speaker notes; traces
  never appear on the slide canvas.
- Multi-cell workbook edits and any deck refresh print the full change list and require
  `--approve` before applying.
- Run `python scripts/office_cli.py profiles status equity-research-core --json` to see pilot and
  migration state. Office output is enabled only after the declared-format pilots pass.

## Degraded mode

Exit 2 means a missing library, LibreOffice or font: the kernel prints the exact
remediation and claims no file. Return the markdown companion with
`data_availability: degraded`; never hand-write a workbook.
