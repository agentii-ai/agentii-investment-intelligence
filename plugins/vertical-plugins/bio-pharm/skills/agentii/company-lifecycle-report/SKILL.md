---
name: company-lifecycle-report
description: "Company lifecycle report — the single-company four-category event review standard (spec 055 FR-B09). Fixes the company boundary and window (IPO first trade → last trade → close → delisting), puts the four event groups on one date frame (A pipeline/approval, Q periodic disclosure, B refinancing, C BD, D M&A), builds the four-cross-section pipeline matrix, the full calendar, the pending-verification list and the computed measures, and ships the per-company JSON, CSVs, static interactive HTML and PPTX. Also runs the CT-only variant for private companies."
sectors: [med.medicines_biotech, med.medical_devices]
multi_ticker_semantics: single_target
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
  - search_knowledge_entries
  - resolve_period
retrieval_scope: unstructured_document_search
min_tool_diversity: 4
parameter_free: false
---

> Methodology: owner's four-category company event review standard; original paraphrase.

## Defaults

| Parameter | Default Value | Rationale |
|-----------|---------------|-----------|
| subject | ticker or company_key | A listed company passes a ticker, a private one a `sponsor:<company_key>`; a name resolves via `gold.companies` |
| observation date | report as_of (latest) | Earlier dates re-run the view with only facts disclosed by then |
| window | IPO first trade → delisting | Both ends must be confirmed; missing end is pending verification |
| language | English only | FR-J05 — no Chinese labels |

## Preflight

Run canonical pre-flight per `contracts/preflight.md`. Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned). Confirm the company identity and the report type `company_lifecycle` before authoring.

## Triggers

- "Build the company lifecycle review for [ticker]."
- "Reconstruct [company]'s four-category event calendar from IPO to delisting."
- "What did [ticker]'s pipeline look like at IPO and at the acquisition announcement?"
- "Re-run the lifecycle review as of [date]."
- "Which quarters has [ticker] not covered with a filing?"
- "List the pending-verification items for [company]'s event data."
- "Do the CT-only lifecycle review for the private company [name]."
- "Export the per-company JSON / pipeline-matrix CSV / filtered-event CSV for [ticker]."
- "Compare the FDA decisions at the close and delisting cross-sections."
- "How many days from IND to approval for [drug]?"

## Production Grounding

- **Company boundary**: legal name, CIK, historical ticker/exchange with renames; `window` = `ipo` (first trade day) · `lastTrade` · `close` (control closing) · `delist` (delisting effective) · `delistBasis` · `source`. Record signing → first formal announcement → last trade → halt → closing → Form 25 → delisting effective; delisting ≠ deregistration; independent operation ends at control closing.
- **Four event groups on one date frame**: A (pipeline R&D/approval, DD-stage numbering 4.1–6.12), Q (`EARNINGS` / `FILING`), B (refinancing), C (BD), D (M&A). Every event carries `id`, `group`, `project`, `stage`, `code`, `label`, `phase`, `actual` / `actualText`, `announcement` (+ `timeET`), `target`, `round`, `deal`, `netM`, `cashM`, `note`, `source`; one event = one fact; a multi-fact announcement splits into rows sharing the announcement link; a transaction shares `deal`; amounts in USD millions, unknown = null.
- **Closed enum**: `group` and `code` come only from `contracts/company-event-codes.md` — an unknown value fails validation. `listingType` ∈ `IPO` · `de-SPAC` · `reverse_merger` · `spin_off`.
- **Computed measures** (natural days, blank when one end missing): listing-relative day (date − first trade day + 1) · disclosure lag (announcement − actual) · stage duration (two confirmed `actual` dates) · M&A duration (close − first formal announcement).
- **Deliverables**: company profile · pipeline matrix at four cross-sections (Day 1 · acquisition announcement · close · delisting) with each FDA decision and `not approved` / `terminated` / `insufficient public disclosure` flags · full calendar ordered by first disclosure · pending-verification list · per-company JSON (`window` / `programs` / `events`) · export set (matrix CSV, filtered-event CSV, blank template) · static interactive HTML · **PPTX primary output** via the 073 shared builder under the 072 report contract.
- **Observation-date view**: show only facts disclosed by that date (`announcement`); earlier observation excludes later information; header shows the full boundary for orientation.
- **Verified JSON override**: an optional filled per-company JSON — user-reviewed facts override derived rows with the same natural key (`group`, `code`, `project`, `actual`); verified-only rows are added; the report marks them; export/import round-trips.
- **CT-only private mode**: entity key = sponsor/company name (no ticker); per-pipeline table + stage bands + approvals via `fda_approval_event.company_id`; every SEC-derived section emits `coverage_gap`; matrix uses a single as-of cross-section.
- **Quarterly coverage check**: a fiscal quarter is covered when at least one filing (10-Q/10-K/6-K/20-F) or earnings transcript exists in `src_documents`; otherwise it is an uncovered period in the pending-verification list (never "no events").
- **Coverage scope**: the 071 `gold.milestone_universe` (2,159 tickers) ∪ the historical acquired/delisted list; outside → explicit `coverage_gap`. One report per issuer (primary ticker); secondary tickers in the historical securities identity block.
- **Fail closed**: required `src_documents`, `clinical_trials_history`, `fda_approval_event`, `fda_calendar_event` (+ the verified JSON) — any unavailable → fail closed; else section-level `coverage_gap`.

## Data Source Priority

**MCP-tools-only**: all inputs via MCP tools (`allowed_tools`); no local/mount/Neon/harness reads; missing tool → `coverage_gap`.

1. `search_documents` / `search_sec_filings` / `read_source_outline` / `read_source_pages` — filings, transcripts, 8-K event tags, 10-K/424B4/S-1.
2. `search_clinical_trials` / `get_clinical_trial` + `clinical_trials_history` — pipeline and stage-band derivation.
3. `search_fda_approvals` / `get_fda_approval` / `get_upcoming_pdufa` / `get_pdufa_decision` — FDA decisions and targets.
4. `search_catalyst_calendar` / `search_adcom_meetings` — catalyst targets and AdCom events.
5. `search_earnings_calendar` / `search_xbrl_facts` / `get_company_financials` — quarterly disclosures, financing, cash.
6. `search_commercial_track` — product-level commercial observations.
7. `search_companies` / `get_company_profile` — identity, aliases, listing.
8. `search_knowledge_entries` — methodology grounding.

## Methodology

### Retrieval Scope
unstructured_document_search

### Retrieval Strategy
1. Fix the company boundary: identity block (`company`, `ticker`, `cik`, `listingType`, `exchange`) and `window`.
2. Rebuild the pipeline (`programs`) from the S-1 and each quarter's report; derive stage bands from `clinical_trials_history` at report time.
3. Extract events from `src_documents` (8-K `secondary_labels`, 10-K/S-1, transcripts) — classify into A/Q/B/C/D with canonical codes; split multi-fact announcements; cite every row.
4. Compute the four measures; build the four-cross-section matrix; run the quarterly coverage check; assemble the pending-verification list.
5. Render the artifacts: per-company JSON, CSVs, blank template, static HTML, PPTX (073 builder, 072 manifest).
6. Close with the four-block variant-perception contract (`contracts/variant-perception.md`).

### Temporal Scope
See frontmatter temporal_scope block. The observation date selects which facts are visible (by `announcement`); default = report as_of.

### Tool Allowlist
See frontmatter allowed_tools.

### Protocol
1. Boundary + window
2. Pipeline rebuild + stage bands
3. Four-group event extraction + canonical codes
4. Measures + matrix + coverage check + pending list
5. Artifacts (JSON · CSV · HTML · PPTX)
6. Variant-perception close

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
| Company outside the coverage set | Explicit `coverage_gap` naming the scope |

## Output File

`{ticker}/{YYYY-MM-DD_HHMM}_company-lifecycle-report_{affix}.pptx` (primary); JSON `company_lifecycle_{ticker}.json`, CSVs, HTML alongside.

## Output Structure

1. **Company boundary & window** — identity block, key dates, evidence
2. **Pipeline matrix** — four cross-sections (Day 1 · acquisition announcement · close · delisting)
3. **Four-category event calendar** — A/Q/B/C/D ordered by first disclosure
4. **Pending-verification list** — missing dates, conflicts, undisclosed amounts
5. **Computed measures** — listing-relative day, disclosure lag, stage duration, M&A duration
6. **Quarterly coverage** — covered vs uncovered periods
7. **Coverage Gaps** — missing surfaces / sections

## Variant Perception

See `contracts/variant-perception.md` — the four-block contract: consensus baseline · variant view · delta and driver · falsifier.

## Error Handling

| Error | Fallback |
|-------|----------|
| Unknown `group` / `code` / `listingType` | Fail validation — only `contracts/company-event-codes.md` values are accepted |
| Missing window boundary | Pending verification — never backfill from the closing date |
| Undisclosed amount | `null` — never zero |
| Required surface unavailable | Fail closed (072 FR-005) |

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
- `references/company-lifecycle-standard.md`
- `references/knowledge-frameworks.md`
- `references/modes.md`
