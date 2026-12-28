# counter-consensus-screen — Knowledge Frameworks

Original paraphrase of publicly taught variant-perception screening discipline (spec 055 FR-F02).
No external research text is quoted.

## What a variant-perception screen is

The screen measures **disagreement with consensus**, not attractiveness. A name is interesting
when the gap between the consensus-implied expectation and our expectation is large and the
evidence behind our view is specific — not when the company is "good", cheap, growing or
momentum-rich.

`variant perception` = the differentiated read the market has not priced. The screen's ranking
key is the **size** of that divergence. Momentum, quality and growth are explicitly out of
scope: a screen that ranks on them has failed the task.

## The per-name four blocks (FR-F01 / FR-F02)

1. **Consensus baseline** — the consensus-implied expectation (company-level consensus via
   `search_earnings_calendar`), with source and as-of date; or the explicit statement
   "no consensus retrievable".
2. **Our expectation** — the variant view built from the pipeline / catalyst / trial / ledger /
   document surfaces; or the explicit statement "no variant view".
3. **The gap and its driver** — the size of the divergence and the specific evidence behind it.
4. **The falsifier** — the observable that would invalidate the variant view (metric + threshold
   + source).

## How the surfaces feed our expectation

- **Approval ledger** (`search_approval_forecasts` / `search_approval_base_rates`) — our
  probability for a pending decision vs what consensus implies.
- **Catalyst calendar** (`search_catalyst_calendar` / `get_upcoming_pdufa`) — scheduled binary
  events the consensus may not be pricing.
- **Clinical-trial status** (`search_clinical_trials` / `get_clinical_trial`) — status moves,
  readout windows.
- **Documents** (`search_documents` / `read_source_outline` / `read_source_pages`) — the
  evidence behind the divergence.

## Anti-filler rule (FR-F04)

A block that restates consensus as the variant fails the eval gate. Where no differentiated view
exists, the screen writes **"no variant view"** rather than filling the block. A consensus
baseline must be cited or declared unretrievable — never fabricated.

## Badge discipline

- `[FACT]` — sourced consensus rows, trial and catalyst rows.
- `[DEDUCTED]` — gap arithmetic, ranking.
- `[VIEW]` — our expectation and the falsifier.

## Institutional / insider signal block (FR-C08, FR-D14, 2026-12-27)

13G/13F accumulation via `search_institutional_holdings` and insider selling / resignation via
`search_insider_trades` — a stated signal block where available (provisional — corpus-only
pattern, no probability adjustment). Unloaded → typed absence; float and short interest remain
excluded (`market_data_stage: none`).
