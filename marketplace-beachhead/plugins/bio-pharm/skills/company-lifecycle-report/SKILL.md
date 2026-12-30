---
name: company-lifecycle-report
description: "Company lifecycle report — the six-dimension single-company review standard (Biotech Stock Review 1.0). Fixes the company boundary and window (IPO first trade → last trade → close → delisting), puts the six dimensions on one date frame (A pipeline/approval, Q filings & call notices, B refinancing, C BD, D M&A, E quarterly earnings), adds ⑤ daily OHLCV and ⑥ quarterly actual-vs-consensus, builds the pipeline matrix, the full calendar, the pending-verification list and the computed measures, and ships the per-company JSON (the 1.0 data JSON verbatim), the 1.0 review.html, CSVs and the PPTX primary. Also runs the CT-only variant for private companies."
sectors: [med.medicines_biotech, med.medical_devices]
multi_ticker_semantics: single_target
market_data_stage: early
temporal_scope:
  default_quarters: 20
  max_quarters: 20
  description: "The full listing window (IPO first trade to delisting) with an observation-date view; up to 20 quarters of history."
allowed_tools:
  - search_documents
  - search_sec_filings
  - read_source_outline
  - read_source_pages
  - search_keyword_in_source
  - search_transcript_turns
  - list_sources
  - search_companies
  - get_company_profile
  - search_clinical_trials
  - get_clinical_trial
  - search_fda_approvals
  - get_fda_approval
  - get_upcoming_pdufa
  - get_pdufa_decision
  - search_adcom_meetings
  - search_approval_forecasts
  - search_catalyst_calendar
  - search_earnings_calendar
  - list_upcoming_earnings
  - search_xbrl_facts
  - get_company_financials
  - get_statement
  - search_commercial_track
  - search_drug_knowledge
  - get_drug_knowledge
  - search_knowledge_entries
  - resolve_period
  - get_price_history
retrieval_scope: unstructured_document_search
min_tool_diversity: 4
parameter_free: false
---

> Methodology: owner's six-dimension Biotech Stock Review 1.0 standard; original paraphrase.

## Defaults

| Parameter | Default Value | Rationale |
|-----------|---------------|-----------|
| subject | ticker or company_key | A listed company passes a ticker, a private one a `sponsor:<company_key>`; a name resolves via `gold.companies` |
| observation date | report as_of (latest) | Earlier dates re-run the view with only facts disclosed by then |
| window | IPO first trade → delisting (or as_of) | Both ends confirmed; missing end is pending verification |
| language | English only | no Chinese labels in the report |
| data JSON | 1.0 data JSON | per-company JSON verbatim; same JSON is the generator input |

## Preflight

Run canonical pre-flight per `contracts/preflight.md`. MCP probe `UNREACHABLE` → stop and report (one wait; no WebSearch/WebFetch or model-memory substitute; `coverage_gap` only when MCP is up). Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself. Confirm the company identity and report type before authoring.

## Triggers

- "Build the company lifecycle review for [ticker]."
- "Reconstruct [company]'s six-dimension review from IPO to delisting."
- "What did [ticker]'s pipeline look like at IPO and at the acquisition announcement?"
- "Re-run the lifecycle review as of [date]."
- "Which quarters has [ticker] not covered with a filing?"
- "List the pending-verification items for [company]'s event data."
- "Do the CT-only lifecycle review for the private company [name]."
- "Export the per-company JSON / daily CSV / earnings CSV for [ticker]."
- "Compare the FDA decisions at the close and delisting cross-sections."
- "How many days from IND to approval for [drug]?"

## Production Grounding

- **Six dimensions**: ① R&D/approval (A) + filings & call notices (Q) · ② refinancing (B) · ③ BD (C) · ④ M&A (D) · ⑤ daily OHLCV · ⑥ quarterly earnings (E).
- **Company boundary**: legal name, CIK, historical ticker/exchange with renames; `window` = `ipo` · `maAnnouncement` · `lastTrade` · `close` · `delist` · `delistBasis` · `asOf` · `source`. Delisting ≠ deregistration.
- **Events**: group `A`–`E`; `code` from the 1.0 vocabulary in `contracts/company-event-codes.md` (raw `CT_*` + reference codes included). Fields per `contracts/company-lifecycle-data-json.md`; B `kind`; `periodAmount` vs `netM` exclusive; optional `alsoProjects`, `approvalId`, `originalGroup`. One event = one fact; amounts USD millions, unknown = null.
- **Per-company JSON** = the 1.0 data JSON verbatim (`contracts/company-lifecycle-data-json.md`): `window` · `programs` · `events` · `trials` (10-column rows) · `daily` · `earnings` · `earningsNotices` · `earningsBasis` · `highlights`.
- **Earnings rules**: EPS $0.01, revenue USD mn 3 dp; actual vs consensus `+` / `-` / `*` / `NA`; a smaller loss is a higher EPS; `session` from `releaseTime` (pre-market reacts same day, post-market next trading day; never borrow the SEC receipt time); `sensitive` = revenue mark flips under `altRevEst`.
- **Observation vs actual date**: the default announcement-date view shows only facts disclosed by the observation date; the actual-date view is ex-post; a target date is never an actual date.
- **Computed measures**: listing-relative day · disclosure lag · stage duration · M&A duration (natural days; blank when an end is missing).
- **No buy/sell signals or investment thresholds** — the 1.0 review keeps facts and sources only.
- **Deliverables**: editable **PPTX primary** (073 shared builder, 072 contract) · export set (pipeline-matrix CSV, filtered-event CSV, blank template, pending-verification list) · 1.0 `review.html` + data JSON · 072 manifest.
- **CT-only private mode**: sponsor/company name key; SEC-derived sections → `coverage_gap`.
- **Quarterly coverage**: covered when a filing (10-Q/10-K/6-K/20-F) or earnings transcript exists in `src_documents`; else uncovered (never "no events").
- **Coverage scope**: `gold.milestone_universe` (2,159 tickers) ∪ historical acquired/delisted list; outside → `coverage_gap`. One report per issuer.
- **Fail closed**: required `src_documents`, `clinical_trials_history`, `fda_approval_event`, `fda_calendar_event` — any unavailable → fail closed; else section-level `coverage_gap`.

## Data Source Priority

**MCP-tools-only**: all inputs via MCP tools (`allowed_tools`); no local/mount/Neon/harness reads; missing tool → `coverage_gap`.

1. `search_documents` / `search_sec_filings` / `read_source_outline` / `read_source_pages` — filings, transcripts, 8-K tags.
2. `search_clinical_trials` / `get_clinical_trial` — pipeline and stage bands.
3. `search_fda_approvals` / `get_fda_approval` / `get_upcoming_pdufa` / `get_pdufa_decision` / `search_catalyst_calendar` / `search_adcom_meetings` — FDA decisions, targets, catalyst and AdCom events.
4. `search_drug_knowledge` / `get_drug_knowledge` — resolve `programs[].drug` (parenthetical alias stripped) to its `chEMBL_id` and set `drugCard` = `https://agentii.ai/v/{chEMBL_id}/med1/page1`; no match or a tool `coverage_gap` → no link + `coverage_gap`. `review.html` adds `card ↗` in the matrix row and a "Drug cards" block (ChEMBL id · drug name · linked paths).
5. `search_earnings_calendar` / `list_upcoming_earnings` / `search_xbrl_facts` / `get_company_financials` — quarterly EPS/revenue actual vs consensus estimates (`search_earnings_calendar`); missing → `coverage_gap`.
6. `get_price_history` — daily OHLCV (⑤); the only `market_data_stage: early` bio-pharm skill; missing → `coverage_gap`.
7. `search_commercial_track` · `search_companies` / `get_company_profile` · `search_knowledge_entries` — commercial observations, identity, methodology grounding.

## Methodology

### Retrieval Scope
unstructured_document_search

### Retrieval Strategy
1. Fix the boundary: identity block (`company`, `ticker`, `cik`, `listingType`, `exchange`) + `window`.
2. Rebuild `programs` from the S-1 and each quarter's report; derive stage bands from `clinical_trials_history`; build `trials` as 10-column rows.
3. Extract events from `src_documents` (8-K `secondary_labels`, 10-K/S-1, transcripts) into A/Q/B/C/D/E with the 1.0 codes; split multi-fact announcements; cite every row.
4. Build `daily` (⑤ OHLCV, date-ascending) and `earnings` (⑥ actual vs consensus, marks, session, reaction); `earningsNotices`, `earningsBasis`, `highlights`.
5. Validate via `prepare.js`; compute measures; build matrix; run coverage check; assemble pending-verification list.
6. Render: data JSON → `generate.cjs` → `review.html`; plus PPTX (073, 072 manifest), CSVs, blank template.
7. Close with the four-block variant-perception contract (`contracts/variant-perception.md`).

### Temporal Scope
See frontmatter temporal_scope block; observation date selects facts by `announcement`, default as_of.

### Tool Allowlist
See frontmatter allowed_tools.

### Protocol
Same order as the Retrieval Strategy steps (1–7).

## Modes

- **Full lifecycle** (default): listed company, IPO → delisting.
- **Observation date**: the same review as of an earlier date (facts disclosed by then only).
- **CT-only**: private company with no SEC filings — per-pipeline table, stage bands, approvals.

## Tool Fallbacks

| Failure | Fallback |
|---------|----------|
| `search_documents` empty for a quarter | That quarter is an uncovered period in the pending-verification list — never "no events" |
| `clinical_trials_history` empty | Stage bands from the latest `search_clinical_trials` rows; label the coverage_gap |
| `fda_approval_event` unavailable | Fail closed (required surface); do not invent approvals |
| daily OHLCV / consensus estimates unavailable | `coverage_gap` on the ⑤ / ⑥ section |
| Company outside the coverage set | Explicit `coverage_gap` naming the scope |

## Output File

`{ticker}/{YYYY-MM-DD_HHMM}_company-lifecycle-report_{affix}.pptx` (primary); data JSON `company_lifecycle_{ticker}.json` (the Biotech Stock Review 1.0 data JSON), the 1.0 `review.html`, CSVs, blank template alongside.

## Output Structure

1. **Company boundary & window** — identity block, key dates, evidence
2. **Six-dimension review** — A · Q · B · C · D · E + daily OHLCV
3. **Pipeline matrix** — cross-sections (Day 1 · acquisition announcement · close · delisting)
4. **Pending-verification list** · 5. **Computed measures** · 6. **Quarterly coverage**
7. **Coverage Gaps** — missing surfaces / sections

## Variant Perception

See `contracts/variant-perception.md` (consensus baseline · variant view · delta and driver · falsifier).

## Error Handling

| Error | Fallback |
|-------|----------|
| Unknown `group` / off-vocabulary `code` | Fail validation — use the 1.0 vocabulary |
| Missing window boundary | Pending verification — never backfill from the closing date |
| Undisclosed amount | `null` — never zero |
| OHLCV / earnings / highlight rule broken | Fail validation (`prepare.js`) |
| Required surface unavailable | Fail closed |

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
- `contracts/company-lifecycle-data-json.md`
- `contracts/company-event-codes.md`
- `references/company-lifecycle-standard.md`
- `references/knowledge-frameworks.md`
- `references/modes.md`
- `assets/biotech-stock-review/` — 1.0 generator (review.html · prepare.js · generate.cjs · entry.html · 新公司空白数据.json)
