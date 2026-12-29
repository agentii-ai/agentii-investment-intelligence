---
name: pitch-deck
multi_ticker_semantics: single_target
description: Investment pitch deck, investment committee presentation, buy-side pitch, sell-side pitch, investment thesis slides, executive summary presentation, financial presentation, board deck, investor presentation, strategy deck
temporal_scope:
 default_quarters: 4
 max_quarters: 8
 description: "Typical lookback: 4 quarters, max: 8"
allowed_tools:
 - search_companies
 - search_xbrl_facts
 - get_company_financials
 - get_company_profile
 - search_earnings_calendar
 - list_xbrl_concepts
 - batch_search
 - get_company_fiscal_calendar
 - get_ticker_coverage
 - list_coverage
 - Bash
retrieval_scope: structured_only
min_tool_diversity: 5
---

# pitch-deck

## Triggers

- Investment pitch deck
- investment committee presentation
- buy-side pitch
- sell-side pitch
- investment thesis slides
- executive summary presentation
- financial presentation
- board deck
- investor presentation
- strategy deck

## Defaults

| Parameter | Default Value | Rationale |
|-----------|---------------|-----------|
| ticker | (required) | Stock symbol to analyze |
| lookback_quarters | 4 | Standard lookback for this skill type |

## Methodology

### 1. Retrieval Scope

This skill operates with `retrieval_scope: structured_only`. It performs structured data retrieval only (XBRL facts, financials, earnings calendar) — no unstructured document search. Document-retrieval tools are excluded from `allowed_tools`.

### 2. Retrieval Strategy

Follows the retrieval strategy decision tree in `contracts/retrieval.md`. Primary branch: **(a) Structured Data Query**. Resolve the canonical ticker first (exact → fuzzy alias → share-class) before any data call.

### 3. Temporal Scope

Default lookback: 4 fiscal quarter(s); maximum: 8. The default balances recency against the trend window this analysis requires.

### 4. Tool Allowlist

Per frontmatter `allowed_tools`:

- `search_companies` — ticker resolution + company context (entity-alias fuzzy match)
- `search_xbrl_facts` — primary structured financial facts (is_primary default)
- `get_company_financials` — consolidated IS/BS/CF highlights
- `get_company_profile` — sector/industry classification + metadata
- `search_earnings_calendar` — EPS actual/estimate/surprise + report dates
- `list_xbrl_concepts` — XBRL concept discovery for non-standard line items (`namespace` param; default `us-gaap` — use `ifrs-full` for foreign filers)

### 5. Protocol

1. **Pre-flight (mandatory)**: call `get_company_fiscal_calendar/{ticker}` then `get_ticker_coverage/{ticker}`; route on coverage.
2. **Concept discovery** (non-standard concepts only): `list_xbrl_concepts(query=<term>, ticker=<T>)`.
3. **Structured retrieval**: `search_xbrl_facts(ticker, concept=[...], fiscal_year=[...])` (is_primary default) and/or `get_company_financials/{ticker}`.
4. **Batch rule**: 3+ same-tool queries → consolidate via `batch_search` (≤8 sub-queries).
5. **Output**: write the deliverable per `## Output File`, then append to `agentii.md`.

## Deliverable Chain

**Inputs** → **Build** → **Validate** → **Output** → **Next**

1. **Inputs**: resolved ticker + structured facts (`search_xbrl_facts`, `get_company_financials`) and any filing pages from the three-layer protocol.
2. **Build**: author a **deck-spec v2.2** slide plan and run `Bash: python scripts/office_cli.py build-pptx --spec {ticker}/deck.json --out {ticker}/{YYYY-MM-DD_HHMM}_{kind}_{affix}.pptx --model {ticker}/model.xlsx --template house-pitch-deck`. The pitch grammar is normative:
   - the sequence is `title_thesis → company_snapshot → industry_context → business_overview → 3–6 × pillar → catalyst → valuation/financials → comparison → risk_rebuttal → returns_ask → disclaimer`; `industry_context`, `business_overview` and `comparison` are optional, and `valuation`/`financials` share one slot (`valuation/financials`), every other archetype is required;
   - the page budget is duration-based (`slide_budget.minutes`, 8–12 counted slides for ten minutes; appendix and the full disclaimer are excluded); there is **no executive summary page**;
   - every content title is at most **12 words** and every content slide declares `archetype`, `message` (the one-sentence key message), `evidence_refs` (data refs), `exhibit_ref`, `binding_refs`, `trace_refs`, a source footer and speaker notes;
   - declare `content_blocks` (`bullets`/`table`/`chart`/`diagram`/`kpi_cards`/`timeline`) for the page's exhibit; the kernel renders `kpi_cards`, `timeline`, `diagram` and `bullets` natively, and a block can be the exhibit when the page has no table/chart (a bullets-only page is refused);
   - `title_thesis` carries `consensus_contrast`; `valuation` carries `valuation_method` (`multiple`/`sotp`/`bridge`/`dcf`/`other`) and `assumptions`; a catalyst block carries `observable_event`, `horizon` and optionally `catalyst_type`; a risk block carries `severity` 1–5;
   - author `pitch_rubric` with all five FR-085 dimensions (`thesis_clarity`, `evidence_quality`, `catalyst_specificity`, `valuation_rigor`, `risk_handling`) and optionally `falsification`; a partial block is recorded `incomplete`, not `scored`;
   - every `trace_refs` entry of the form `Sheet!Cell` must exist in the supplied model, and every binding's `expected_value` must match the model; the kernel resolves both and fails the `traceability` gate otherwise. Keep `slides[].trace_refs` and `speaker_notes[].trace_refs` consistent.
   The shared kernel owns the theme, native objects, notes traces, render QC and the manifest; do not write python-pptx formatting code in this skill. Exit 2 or 4 returns the exact remediation; fall back to the `.md` slide spec only when the kernel cannot run.
3. **Validate**: run the `## Validation Gates` below.
4. **Output**: write the artifact path per `## Output File`.
5. **Next**: append to `agentii.md`; hand off to a downstream pitch/review skill if requested.

## Disclaimer (Q139/T137) — REQUIRED, template-owned

This output is **presentation-shaped**, so it MUST carry the canonical disclaimer from
`scenarios/templates/disclaimer.md` — verbatim, not restated or paraphrased. The
clause set is the contract; the wording is the workspace's rendering (Q126).

- **Rule 1**: include the block as authored. Do not write your own.
- **Rule 2**: `[WORKSPACE]` / `[AS_OF]` / `[GENERATED]` are FILLED, never shipped.
  An unfilled placeholder fails the output gate.
- **Rule 4**: the disclaimer states what the document IS; the badges, `epistemic_state`
  and coverage-gaps sections state what each claim IS. Do not let the disclaimer carry
  a burden the body should.

**Why this is written here rather than assumed.** The native deck has a producer and a
house template since spec 073 Phase 7 (2026-11-25): `house-pitch-deck` is registered in
`templates/office/registry.yaml`, and `build-pptx` mounts the disclaimer as the final
slide. The requirement remains explicit because the template owns the wording and the
kernel owns the placement; a hand-written deck must not restate either.

## Output File

Primary deliverable: `{ticker}/{YYYY-MM-DD_HHMM}_pitch-deck_{affix}.pptx` — native PowerPoint binary via the shared Office kernel (`scripts/office_cli.py build-pptx`) per `contracts/office-tooling.md`. Degraded fallback: `{ticker}/{YYYY-MM-DD_HHMM}_pitch-deck_{affix}.md` when `python-pptx` is absent (FR-044).

## Output Structure

1. **Executive Summary** (≤200 words) — headline conclusions for the analysis.
2. **Data Sources** — filings + structured endpoints used, with `{ticker} {citation_id} page<N>` citations.
3. **Analysis** — the core findings, tables, and commentary for this dimension.
4. **Key Metrics** — the quantitative results with QoQ/YoY context where relevant.
5. **Coverage Gaps & Citations** — data not retrievable + citation index.

**Citations & memory**: follow `contracts/citation-and-memory.md` — ≥1 citation per 200 words; every material fact, table row, and metric is immediately followed by its inline clickable `https://agentii.ai/v/{ticker}/{citation_id}/{N}` link; a bottom **Citations** section provides a non-duplicative roll-up index; the closing TUI reply includes a compact **Key Citations** list (headline 5–10 facts) of clickable `/v/` URLs; and append the run to `agentii.md` per `contracts/agentii-md-schema.md`.

## Preflight


Run canonical pre-flight per `contracts/preflight.md`. MCP probe `UNREACHABLE` → stop and report (one wait; no WebSearch/WebFetch or model-memory substitute; `coverage_gap` only when MCP is up).

Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned).

## Memory & Snapshot

- **Memory load** (pre-flight): load prior workspace context for the ticker before retrieval — see `contracts/memory-load.md`.
- **Structured output frontmatter**: emit the FR-090 block (`key_metrics`, `conclusions`, `facts_count`, `deducted_count`, `views_count`, `citation_count`) per `contracts/output-frontmatter-schema.md`.
- **Snapshot synthesis**: after writing the deliverable, update the two-tier snapshot and classify findings as `[FACT]`/`[DEDUCTED]`/`[VIEW]` — see `contracts/snapshot-synthesis.md`.
- **Session archival**: record the run under `sessions/{YYYY-MM-DD}/` and update `sessions/INDEX.md` per `contracts/session-format.md`.

## Final Summary (TUI)

End the closing chat reply with a compact **Key Citations** list (headline 5–10 facts), each a clickable `https://agentii.ai/v/{ticker}/{citation_id}/{N}` link, so the user can cmd+click straight to the exact SEC page. See `contracts/citation-and-memory.md`.

## Error Handling

| Error | Action |
|-------|--------|
| Ticker not found | Suggest checking spelling or trying list_coverage |
| No data available | Flag in Coverage Gaps, proceed with available data |
| API key invalid | Direct user to agentii.ai/api-keys |
| MCP server unreachable | Retry once; if persistent, halt with AGENTII_MCP_UNREACHABLE |
