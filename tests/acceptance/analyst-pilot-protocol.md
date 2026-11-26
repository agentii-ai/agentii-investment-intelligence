# Analyst usability pilot protocol — SC-018

**Status**: not_run (2026-11-25). No survey result is claimed.

## Objective

Measure whether analysts can use the delivered workbook and deck without reformatting:
at least 80% of participating analysts rate the workbook usable as delivered, and at
least 70% rate the deck the same.

## Participants

- 5–8 analysts who normally build or review financial models/decks.
- At least two participants from each of: private equity, equity research, and a
  corporate/FP&A or industry-analysis role.
- Participants must not be the kernel implementers.

## Materials

- One workbook built from `3-statement.json` or a vertical pilot.
- One deck built from `pitch-12.json` or a vertical pilot.
- The companion summary and manifest for each artifact.
- A short task sheet: find the revenue driver, change one assumption, identify the
  source of one input, find the deck trace behind one figure, and comment on one cell
  or slide.

## Procedure

1. Deliver the files and the task sheet; do not provide a walkthrough.
2. Observe (do not coach) for 20 minutes per artifact.
3. Ask each participant to rate “usable without reformatting” on a 1–5 scale and to
   name the first change they would make.
4. Collect comments; the kernel's review path may be used to resolve them.
5. Record the response count, usable percentage, median time-to-task and verbatim
   blockers in the acceptance record.

## Pass rule

- Workbook: ≥80% rate 4 or 5.
- Deck: ≥70% rate 4 or 5.
- If the threshold is not met, the result is failed; do not average it away or replace
  it with an automated proxy.

## Record

Until the pilot is run, SC-018 remains `not_run`. A later run appends the date,
participant count, per-artifact percentages and blockers to this file and to
`release-checklist.md`.
