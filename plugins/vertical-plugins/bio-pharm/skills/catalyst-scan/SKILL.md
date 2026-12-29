---
name: catalyst-scan
description: "Catalyst scan — a cross-modality, date-window scan of every scheduled binary event over the covered universe or a caller-supplied watchlist (spec 055 FR-I01–I06). Every row carries event type, date and its precision (exact / period_only / window), verification status (confirmed / reported / estimated), clock type, cash runway, the two-sided outcome framing and a source citation. Deterministic and byte-stable; ranks by event date and binary materiality, never by price momentum."
sectors: [med.medicines_biotech, med.medical_devices]
multi_ticker_semantics: basket_v1_1
temporal_scope:
  default_quarters: 4
  max_quarters: 8
  description: "Scan window from the report date forward: one quarter by default, up to 8 quarters; a window is required and stated."
allowed_tools:
  - search_catalyst_calendar
  - get_upcoming_pdufa
  - get_pdufa_decision
  - get_device_decision
  - search_adcom_meetings
  - search_acip_events
  - search_clinical_trials
  - get_clinical_trial
  - search_fda_approvals
  - search_approval_forecasts
  - search_approval_base_rates
  - get_company_drugs
  - get_company_devices
  - search_companies
  - get_company_profile
  - get_company_financials
  - search_xbrl_facts
  - get_company_fiscal_calendar
  - search_earnings_calendar
  - resolve_period
  - search_knowledge_entries
retrieval_scope: structured_only
min_tool_diversity: 3
parameter_free: false
---

> Methodology follows publicly taught catalyst-calendar and binary-event review discipline; all text is an original paraphrase.

## Defaults

| Parameter | Default Value | Rationale |
|-----------|---------------|-----------|
| window | next 2 quarters | Every scan states its window; the caller may set `date_from` / `date_to` |
| universe | caller watchlist | A caller-supplied watchlist, or the covered med universe on request |
| event types | all five legs | PDUFA/decision · AdCom · trial readout · device decision · ACIP |
| ranking | event date then binary materiality | Never price momentum |

## Preflight

Run canonical pre-flight per `contracts/preflight.md`. MCP probe `UNREACHABLE` → stop and report (one wait; no WebSearch/WebFetch or model-memory substitute; `coverage_gap` only when MCP is up). Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned). Confirm the scan window and the source freshness before framing any row.

## Triggers

- "What catalysts are coming for [ticker] in the next quarter?"
- "Scan the watchlist for binary events in the next 90 days."
- "List every PDUFA date in the next two quarters."
- "Which AdCom meetings are scheduled?"
- "What trial readouts land next quarter?"
- "Any device decisions or ACIP votes coming up?"
- "Show the cash runway beside each binary event."
- "Give me the two-sided framing for [company]'s next catalyst."
- "Which catalyst has the nearest date and the biggest binary materiality?"
- "Scan the med universe for readout windows."
- "What changed in the catalyst calendar since last week?"
- "Which of these events have a clock type of resubmission?"

## Production Grounding

- **Every row carries**: event type, the date and its **precision** (`exact` · `period_only` · `window`), the **verification status** (`confirmed` · `reported` · `estimated`), a source citation, and the **clock type**.
- **Never fabricate a date**: an unknown date is a declared gap, never a placeholder. A period-only event is never shown as an exact date.
- **Clock type** (FR-I02): first-cycle review · resubmission (Class A / Class 1 / other) · 3-month extension · RTF · priority review — the clock determines the applicable base rate. Unknown = state the gap; never default to first-cycle.
- **Cash runway / dilution clock** (FR-I03): show each binary event next to the company's cash runway in months with the as-of date, where cash and burn are retrievable from the financial surfaces; otherwise `coverage_gap`. Never invent or infer a runway from a generic sector assumption.
- **Two-sided binary-event framing** (FR-I04): what the event decides and the outcome on each side (e.g. approval → launch vs CRL → remedy path), plus the four-block variant-perception contract. The scan is a discovery surface, not a probability claim: where a probability is required, delegate to `fda-approval-forecast` and cite the ledger entry (`search_approval_forecasts`) — never invent a number.
- **Event-and-clock ontology** (FR-I05, methodology only): the CRL taxonomy (efficacy · CMC-only · labeling-only · RTF), AdCom-as-risk-amplifier and no-AdCom-as-de-risking signals, resubmission-clock arithmetic and the cash-runway-beside-catalyst convention.
- **Deterministic and byte-stable** for identical inputs (FR-I06); state the scan window and source freshness; rank by event date and binary materiality — never by price momentum.
- Fully functional at `market_data_stage: none`; a market-data-only ranking is out of scope.
- Badge discipline: `[FACT]` sourced rows, `[DEDUCTED]` derived reads, `[VIEW]` judgments.

## Data Source Priority

1. `search_catalyst_calendar` — the unified event calendar (date precision, verification status, clock type, date history).
2. `get_upcoming_pdufa` / `get_pdufa_decision` / `get_device_decision` — PDUFA and device decision legs.
3. `search_adcom_meetings` / `search_acip_events` — AdCom and ACIP legs.
4. `search_clinical_trials` / `get_clinical_trial` — trial readout windows.
5. `search_approval_forecasts` / `search_approval_base_rates` — the delegated probability and its basis.
6. `get_company_financials` / `search_xbrl_facts` — cash, burn and the runway clock.
7. `get_company_drugs` / `get_company_devices` / `search_companies` / `get_company_profile` — company context.
8. `search_knowledge_entries` — methodology grounding.

## Methodology

### Retrieval Scope
structured_only

### Retrieval Strategy
1. Fix the scan window (`date_from` / `date_to`) and the universe (a caller watchlist or the covered universe).
2. Pull each leg: `search_catalyst_calendar` first; backfill per-leg queries.
3. Attach the clock type per row (unknown → gap statement), then the cash runway in months + as-of.
4. Write the two-sided framing per binary event; delegate any probability to the ledger entry.
5. Rank by event date and binary materiality; state the window and source freshness.
6. Close with the four-block variant-perception contract (`contracts/variant-perception.md`).

### Temporal Scope
See frontmatter temporal_scope block. Every scan states its window; `resolve_period` resolves the period.

### Tool Allowlist
See frontmatter allowed_tools.

### Protocol
1. Window + universe
2. Per-leg pull
3. Clock type + cash runway
4. Two-sided framing + delegated probability
5. Rank + window/freshness statement
6. Variant-perception close

## Modes

- **Watchlist** (default): a caller-supplied watchlist, date-ranked.
- **Universe scan**: the covered med universe.
- **Leg scan**: one event type only (PDUFA / AdCom / readout / device / ACIP).

## Tool Fallbacks

| Failure | Fallback |
|---------|----------|
| `search_catalyst_calendar` empty for a leg | Run the leg's own tool; if still absent, state the leg gap — never invent a date |
| Clock type unknown | State the gap; do not default to first-cycle |
| Cash / burn unavailable | `coverage_gap` on the runway cell |
| Probability requested | Delegate to `fda-approval-forecast`; cite the ledger entry — never invent a number |

## Output File

`{ticker}/{YYYY-MM-DD_HHMM}_catalyst-scan_{affix}.md` (watchlist: `watchlist/{YYYY-MM-DD_HHMM}_catalyst-scan_{affix}.md`)

## Output Structure

1. **Executive Summary** — the window, the count and the nearest material catalysts
2. **Catalyst table** — event type · date + precision · verification · clock type · cash runway · source
3. **Two-sided framing** — per binary event: what it decides, each side, the delegated probability / ledger ref
4. **Date history** — superseded dates and their reasons where one exists
5. **Window & freshness** — the scan window and the source freshness
6. **Variant Perception** — the four-block contract
7. **Coverage Gaps** — missing dates, unknown clocks, unretrievable runway

## Variant Perception

Close with the four-block contract in `contracts/variant-perception.md`: consensus baseline (source + as-of, or "no consensus retrievable") · variant view (or "no variant view") · delta and driver · falsifier (metric + threshold + source).

## Error Handling

| Error | Fallback |
|-------|----------|
| No rows in the window | State it plainly — an empty window is a valid result; never pad |
| Period-only precision | Return `period_only`; never coerce to an exact date |
| Unknown clock type | Gap statement; no default |
| Missing source citation | Row goes to the gap list — no unsourced row |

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
- `references/event-clock-ontology.md`
- `references/knowledge-frameworks.md`
- `references/modes.md`
