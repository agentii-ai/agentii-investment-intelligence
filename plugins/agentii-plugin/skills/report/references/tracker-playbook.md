# Clinical-trial tracker — authoring playbook

**Type**: `tracker` · **Badge**: TRACKER · **Cadence**: recurring

## What this report is

A period-over-period diff of the covered clinical-trial universe. It is a
classification product, not a valuation note: it tells the reader what changed,
in which category, and what it means for the covered name.

## The 11 fixed categories

The skeleton is the corpus's stable set. Every category appears in the report,
in this order, even when empty:

1. New Trials
2. Suspended
3. Withdrawn
4. Terminated
5. Recruiting
6. Recruitment Complete
7. Completed
8. Ahead
9. Delayed
10. Upsized
11. Downsized

An empty category carries an explicit placeholder: **"No changes this period."**
Never omit a category, and never fabricate a change to fill it.

## Method

1. Load the prior-period baseline (`report/prior-period.json`).
2. Load the current trial records (the platform's trial/change feed).
3. Classify every change into exactly one category.
4. For each category, build the exhibit table with the same schema:
   `Company | Drug | Stage | Event/Study title | Primary Completion | Status |
   Previous Status | Est. Size | Identifier`.
5. On page 1, write the change digest: one bullet per non-empty category, each
   pointing at its exhibit. Bullets state what changed and why it matters.
6. Add coverage notes: names with no changes, data gaps, and any registry
   questions.

## Data sources

- `report/prior-period.json` — the baseline (required; no baseline = fail closed).
- The platform's clinical-trial change capability (trial search + status diff).
- Filing citations for the company/asset names — full view-page URLs copied
  verbatim from the pack (`agentii.ai/v/{owner}/{citation_id}/{page}`), and a
  view-page link of the trial class where the change feed exposes one.

## Failure modes to avoid

- Omitting an empty category.
- A tracker with no prior-period baseline.
- A table without the standard columns.
- A page-1 digest that lists raw registry rows instead of changes.
- A "no changes" run with no coverage note.

## Delivery checklist

- Prior-period baseline present and non-empty.
- 11 categories present in order; placeholders where empty.
- One exhibit per non-empty category.
- Page-1 digest bullets point at exhibits.
- Assemble and render pass; pages visually reviewed.
