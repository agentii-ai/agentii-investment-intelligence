---
name: counter-consensus-screen
description: "Counter-consensus screen — ranks covered med names by the SIZE of variant perception, not by absolute attractiveness (spec 055 FR-F02). Per name it reports the consensus-implied expectation, our expectation, the gap, the corroborating evidence and the falsifier. Runs at market_data_stage: none using company-level consensus (earnings calendar) plus the pipeline, catalyst, trial and document surfaces; it is not a momentum, quality or growth screen."
sectors: [med.medicines_biotech, med.medical_devices]
multi_ticker_semantics: basket_v1_1
temporal_scope:
  default_quarters: 4
  max_quarters: 8
  description: "Consensus and our expectation as of the report date, over the trailing 4 quarters of catalyst / trial history; up to 8 quarters on request."
allowed_tools:
  - search_earnings_calendar
  - list_upcoming_earnings
  - search_companies
  - get_company_profile
  - search_clinical_trials
  - get_clinical_trial
  - search_approval_forecasts
  - search_approval_base_rates
  - get_adcom_decision
  - search_catalyst_calendar
  - get_upcoming_pdufa
  - search_fda_approvals
  - search_institutional_holdings
  - search_insider_trades
  - search_documents
  - read_source_outline
  - read_source_pages
  - search_knowledge_entries
  - search_investment_cases
  - search_by_analogue
retrieval_scope: unstructured_document_search
min_tool_diversity: 3
parameter_free: false
---

> Methodology follows publicly taught variant-perception screening discipline; all text is an original paraphrase.

## Defaults

| Parameter | Default Value | Rationale |
|-----------|---------------|-----------|
| universe | covered med universe | The screen ranks the names it is given, or the covered universe on request |
| ranking | size of variant perception | The product is the divergence; absolute attractiveness is not the ranking key |
| consensus source | company-level consensus (`search_earnings_calendar`) | The consensus baseline is sourced and dated, never assumed |
| differentiated view | required per name | Where none exists the row states "no variant view" |

## Preflight

Run canonical pre-flight per `contracts/preflight.md`. MCP probe `UNREACHABLE` → stop and report (one wait; no WebSearch/WebFetch or model-memory substitute; `coverage_gap` only when MCP is up). Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned). Confirm the covered universe and the consensus source before ranking any name.

## Triggers

- "Screen the med universe for the biggest variant perception."
- "Which names do we disagree with consensus on most?"
- "Rank [watchlist] by size of the divergence from consensus."
- "Where is the consensus-implied expectation most wrong?"
- "Show the gap between consensus and our view for [ticker]."
- "What is the corroborating evidence behind the [ticker] variant view?"
- "Which name has the largest gap and what would falsify it?"
- "Run the counter-consensus screen on the priority cohort."
- "Where is consensus pricing in a catalyst we think differently about?"
- "What is the falsifier for our [ticker] variant view?"
- "Rank the basket by divergence — not by attractiveness."
- "Which med names have no variant view?"

## Production Grounding

- **Ranking on divergence is the product** (FR-F02): the screen orders names by the SIZE of variant perception — not by momentum, quality, growth or absolute attractiveness. It MUST NOT degrade into any of those screens.
- **Per name**: consensus-implied expectation · our expectation · the gap · the corroborating evidence · the falsifier.
- **Consensus baseline** comes from company-level consensus (`search_earnings_calendar`), with its source and as-of date; where no consensus is retrievable the row states it explicitly (never a fabricated baseline).
- **Our expectation** is built from the pipeline / catalyst / trial / document surfaces — CT status, catalyst calendar, the approval-forecast ledger, trial readouts, filings.
- **Corroborating evidence** is cited material per gap — never a restated consensus.
- **Falsifier** per name: mechanically checkable (metric + threshold + source).
- **"No variant view"** is an explicit row value — never a silently dropped name.
- Runs at `market_data_stage: none` — no price-momentum input.
- Closes with the four-block variant-perception contract (`contracts/variant-perception.md`) — the screen's per-name rows ARE the four blocks.
- Badge discipline: `[FACT]` sourced rows, `[DEDUCTED]` gap arithmetic, `[VIEW]` the variant view.
- **Institutional / insider signal block** (FR-C08, FR-D14): 13G/13F accumulation via `search_institutional_holdings` and insider selling / resignation via `search_insider_trades` — a stated signal block where available; unloaded → typed absence; float and short interest remain excluded (`market_data_stage: none`).

## Data Source Priority

1. `search_earnings_calendar` / `list_upcoming_earnings` — company-level consensus.
2. `search_approval_forecasts` / `search_approval_base_rates` — our expectation for pending decisions (the ledger).
3. `search_catalyst_calendar` / `get_upcoming_pdufa` — the scheduled catalysts.
4. `search_clinical_trials` / `get_clinical_trial` — trial status and readouts.
5. `search_fda_approvals` — approval history.
6. `search_documents` / `read_source_outline` / `read_source_pages` — filings and transcripts for the evidence.
7. `search_companies` / `get_company_profile` — company context and coverage.
8. `search_institutional_holdings` / `search_insider_trades` — the institutional / insider signal block (13G/13F accumulation, insider selling / resignation).
9. `search_knowledge_entries` / `search_investment_cases` / `search_by_analogue` — method and analogue grounding.

## Methodology

### Retrieval Scope
unstructured_document_search

### Retrieval Strategy
1. Fix the universe and the as-of date; resolve each name to its company identity.
2. Pull the consensus baseline per name (`search_earnings_calendar`) with source and date; mark "no consensus retrievable" where absent.
3. Build our expectation from the pipeline / catalyst / trial / ledger surfaces.
4. Measure the gap (the size of the divergence) and attach the corroborating evidence, cited.
5. Write the falsifier (metric + threshold + source); mark "no variant view" where none exists.
6. Rank by the size of variant perception; close with the four-block contract.

### Temporal Scope
See frontmatter temporal_scope block. Consensus and our expectation are as-of the report date.

### Tool Allowlist
See frontmatter allowed_tools.

### Protocol
1. Universe + identity
2. Consensus baseline (sourced + dated)
3. Our expectation (pipeline / catalyst / trial / ledger)
4. Gap + evidence
5. Falsifier
6. Rank by divergence + variant-perception close

## Modes

- **Universe** (default): rank the covered med universe by size of variant perception.
- **Watchlist**: rank a caller-supplied basket.
- **Single name**: one name's four blocks in depth.

## Tool Fallbacks

| Failure | Fallback |
|---------|----------|
| `search_earnings_calendar` empty for a name | State "no consensus retrievable" — never fabricate a baseline |
| No pipeline / trial / ledger coverage | Row carries `coverage_gap`; do not rank on a guess |
| `search_documents` unavailable | Use structured surfaces only; mark the evidence gap |
| No differentiated view exists | State "no variant view" explicitly — never restate consensus as a variant |

## Output File

`watchlist/{YYYY-MM-DD_HHMM}_counter-consensus-screen_{affix}.md` (single name: `{ticker}/{YYYY-MM-DD_HHMM}_counter-consensus-screen_{affix}.md`)

## Output Structure

1. **Executive Summary** — the size of the divergence, the top names
2. **Ranked screen** — name · consensus baseline · our expectation · gap · falsifier
3. **Per-name blocks** — the corroborating evidence, cited
4. **No-variant-view names** — explicit rows
5. **Variant Perception** — the four-block contract
6. **Coverage Gaps** — missing consensus, missing pipeline / trial data

## Variant Perception

Close with the four-block contract in `contracts/variant-perception.md`: consensus baseline (source + as-of, or "no consensus retrievable") · variant view (or "no variant view") · delta and driver · falsifier (metric + threshold + source).

## Error Handling

| Error | Fallback |
|-------|----------|
| No consensus retrievable | Explicit "no consensus retrievable" — never a fabricated baseline |
| No variant view | Explicit "no variant view" — never fill with restated consensus |
| No coverage for a name | `coverage_gap` row; do not rank an unmeasured name |
| Empty universe | State it plainly; never pad with names outside the universe |

## Memory Load

See `contracts/memory-load.md`.

## Snapshot

See `contracts/snapshot-synthesis.md`.

## Final Summary (TUI)

Include ### Key Citations block with 0-10 clickable /v/ URLs.

## References

- `contracts/variant-perception.md`
- `contracts/citation-and-memory.md`
- `contracts/output-frontmatter-schema.md`
- `contracts/memory-load.md`
- `contracts/snapshot-synthesis.md`
- `contracts/preflight.md`
- `references/knowledge-frameworks.md`
- `references/modes.md`
