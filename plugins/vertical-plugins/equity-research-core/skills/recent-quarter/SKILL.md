---
name: recent-quarter
multi_ticker_semantics: single_target
description: Recent quarter performance analysis, quarterly earnings review, last quarter results, quarterly financial performance, analyze recent quarter, Q4 earnings, quarterly revenue breakdown, EPS this quarter, margin analysis recent quarter, sequential growth, quarterly performance review
essentials_modes: [consolidated-p-and-l, margin-analysis, earnings-vs-consensus]
temporal_scope:
 default_quarters: 1
 max_quarters: 4
 description: "Resolve the quarter with resolve_period, then use its period_id. Recent quarter analysis focuses on the most recent quarter's P&L; max 4 quarters for sequential trend. as_of is the knowledge cutoff; no widen fallback."
allowed_tools:
 - search_companies
 - resolve_period
 - search_xbrl_facts
 - get_company_financials
 - get_company_profile
 - search_earnings_calendar
 - get_company_fiscal_calendar
 - get_ticker_coverage
 - list_xbrl_concepts
 - batch_search
 - search_knowledge_entries
 - get_knowledge_entry
 - search_by_analogue
 - search_documents
 - read_source_outline
 - search_keyword_in_source
 - read_source_pages
 - search_insider_trades
 - search_institutional_holdings
retrieval_scope: unstructured_document_search
min_tool_diversity: 8
---

# Recent Quarter Performance

## Preflight


Run canonical pre-flight per `contracts/preflight.md`. MCP probe `UNREACHABLE` → stop and report (one wait; no WebSearch/WebFetch or model-memory substitute; `coverage_gap` only when MCP is up).

Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned).
## Triggers

- analyze recent quarter performance for {ticker}
- quarterly earnings review for {ticker}
- last quarter results {ticker}
- quarterly financial performance {ticker}
- analyze {ticker} recent quarter
- {ticker} Q4 earnings
- {ticker} quarterly revenue breakdown
- EPS this quarter {ticker}
- margin analysis recent quarter {ticker}
- sequential growth {ticker}

## Defaults

| Parameter | Default | Notes |
|-----------|---------|-------|
| lookback_quarters | 1 | Single most-recent quarter |
| include_sequential | true | Show QoQ growth rates |

## Methodology

### 1. Retrieval Scope

This skill performs **structured data retrieval** (XBRL facts + earnings calendar) plus earnings call transcript document search (`search_documents(form_type="earnings_call_transcript")` → `read_source_pages`) to cross-reference management's call commentary against the reported quarter. Business-model structural analysis is handled by `/agentii:business-model` . This skill is TEMPORAL/QUANTITATIVE .

### 2. Retrieval Strategy

1. **Resolve the period first (mandatory)**: `resolve_period(ticker, "last quarter" or the user's period, as_of?)`; use the fiscal reading's `period_id`. Then `get_ticker_coverage/{ticker}` and route based on coverage. `get_company_fiscal_calendar` supplies declared periods/gaps, never a month-derived quarter.
2. **XBRL retrieval**: `search_xbrl_facts(ticker, concept=["Revenues","GrossProfit","OperatingIncomeLoss","NetIncomeLoss","EarningsPerShareDiluted"], period_id=<fiscal period_id>)` — returns `is_primary: true` rows by default.
3. **Earnings calendar**: `search_earnings_calendar(ticker, fiscal_year=<resolved fiscal year>)` — returns EPS actual/estimate/surprise. Read `date_basis` and `fiscal_source`; an estimate is not an observed date or a fiscal boundary.
4. **Consolidated P&L**: `get_company_financials(ticker, fiscal_year=<resolved fiscal year>, fiscal_period=<resolved fiscal period>)` returns IS/BS/CF highlights for that authority period.
5. **Knowledge cutoff**: pass `as_of` on every historical/point-in-time call; never use the wall clock. If the period is absent, return the typed absence and coverage gap; do not widen the date range.

**Read before you quote.** A page's `description` is platform-generated — never quote it; `read_source_pages` that page and quote its `page_content` (`contracts/retrieval.md` § *Three-Layer Document Protocol*).

### 3. Temporal Scope

Default: 1 fiscal quarter (max 4). This skill is a temporal snapshot of the most recent quarter's financial performance.

### 4. Tool Allowlist

See frontmatter `allowed_tools`.

Retrieval layers: `search_documents` discovers transcripts and filings; `read_source_outline` gives the page map — **narrow it with `page_from`/`page_to`** on long transcripts or filings — then `read_source_pages` reads only the pages it identifies; `search_xbrl_facts`/`get_company_financials` carry the reported figures; `get_company_fiscal_calendar` supplies declared periods; `resolve_period` runs before any period-scoped call. `resolve_period` is the first call for any named period; `search_xbrl_facts(period_id=...)` is the primary data source for consolidated P&L metrics; `search_earnings_calendar` provides EPS actuals, estimates, and surprise data; `get_company_fiscal_calendar` supplies declared periods/gaps, never a month-derived quarter; `search_documents(form_type="earnings_call_transcript")` + `read_source_pages` cross-reference management commentary. Deep structural analysis belongs to `/agentii:business-model` .

### 5. Protocol

Follow the five-step retrieval sequence above; produce the P&L progression table with QoQ/YoY growth,
margin trend data, and the earnings-vs-consensus comparison, attaching `temporal_frame`. A typed absence
still applies where the period is not resolved.

**Temporal routing (spec 070).** Call `resolve_period` first; carry `period_id`, `period_role`,
`horizon`. Route on `(form_type, period_id, period_role)`. Actuals: `search_documents` +
`search_xbrl_facts`, reported/lagging. Guidance: `search_documents(ticker,
period_role='guidance')`, projected `target_period_id`, leading. Narrow large sets with
`search_keyword_in_source`. Table: `contracts/retrieval.md`.

## Modes (5 — temporal / quantitative)

**This skill is temporal/quantitative ONLY.** Structural analysis (business model classification, product-line decomposition, channel analysis) belongs to `/agentii:business-model` . Modes below focus on quarterly P&L data, growth rates, margins, and earnings vs. consensus.

Addressable modes: `--mode=<slug>` / `--modes=<s1>,<s2>` / `--mode=all` (see [Mode syntax](../../../../docs/commands/MODE_SYNTAX.md)); definitions and output templates live in `references/modes.md`.

## Tool Fallbacks

Per-tool failure modes and fallback actions are tabulated in `references/tool-fallbacks.md`.

## Output File

**Deterministic gate (spec 067).** Before writing the deliverable, resolve the kit root
(`contracts/kit-root.md`) and run the gate:

```bash
# --- resolve the agentii kit root (contracts/kit-root.md) ---
KIT=""
# resolve the kit root — contracts/kit-root.md (override → workspace kit → plugin kit → HOME → checkout)
if [ -n "${AGENTII_KIT_ROOT:-}" ] && [ -f "$AGENTII_KIT_ROOT/scripts/agentii_cmd.py" ]; then KIT="$AGENTII_KIT_ROOT"; fi
d="$PWD"
while [ -z "$KIT" ] && [ "$d" != "/" ]; do
  [ -f "$d/.claude/agentii-kit/scripts/agentii_cmd.py" ] && KIT="$d/.claude/agentii-kit"
  d="$(dirname "$d")"
done
if [ -z "$KIT" ] && [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -f "$CLAUDE_PLUGIN_ROOT/kit/scripts/agentii_cmd.py" ]; then KIT="$CLAUDE_PLUGIN_ROOT/kit"; fi
for c in "$(cat "$HOME/.claude/skills/.kit-root" 2>/dev/null)" "$(cat "$HOME/.claude/skills/agentii/.kit-root" 2>/dev/null)" "$HOME/.claude/agentii-kit"; do
  [ -z "$KIT" ] && [ -n "$c" ] && [ -f "$c/scripts/agentii_cmd.py" ] && KIT="$c"
done
d="$PWD"
while [ -z "$KIT" ] && [ "$d" != "/" ]; do
  [ -f "$d/scripts/agentii_cmd.py" ] && KIT="$d"
  d="$(dirname "$d")"
done
[ -n "$KIT" ] || { echo "agentii kit not found — see contracts/kit-root.md" >&2; exit 1; }
[ -f "$KIT/scripts/validation_gate.py" ] || {
  echo "validation_gate.py missing from $KIT." >&2
  echo "That checkout is stale — $KIT/scripts/ should hold the current kit." >&2
  exit 1
}
python3 "$KIT/scripts/validation_gate.py" --artifact <draft-path> --json
```

If the gate reports `withheld: true`, do **not** write the deliverable, `agentii.md`, the snapshot, or the
session archive; record the failure and stop. A gate that did not run records `VACUOUS`, not a pass.

Write the final deliverable to `{ticker}/{YYYY-MM-DD_HHMM}_recent-quarter_{affix}.md` . Example affixes: `consolidated-p-and-l`, `margin-trends`, `earnings-vs-consensus`.

## Output Structure

The deliverable is a structured markdown report written to the path in `## Output File`. Full section-by-section template (headings, tables, and field definitions) lives in `references/output-structure.md`. Required elements:

1. **Executive Summary** — headline conclusions (≤200 words).
2. **Core analysis sections** — per this skill's methodology and analyst modes.
3. **Data classification** — tag findings `[FACT]` / `[DEDUCTED]` / `[VIEW]` per `contracts/snapshot-synthesis.md`.
4. **Coverage Gaps & Citations** — coverage gaps are required; inline `/v/` citations are the citation surface (immediately after each fact). A bottom roll-up index is optional, and where kept it must not repeat a link the prose already carries.
5. **Output frontmatter** — emit the FR-090 structured block per `contracts/output-frontmatter-schema.md`.

**Citations & memory**: follow `contracts/citation-and-memory.md` — ≥1 inline clickable `https://agentii.ai/v/{ticker}/{citation_id}/{N}` citation per 200 words, immediately after each fact; a bottom roll-up index is optional; the closing reply's **Key Citations** list carries 5–10 `/v/` links; append the run to `agentii.md` per `contracts/agentii-md-schema.md`.

## Memory & Snapshot

- **Memory load** (pre-flight): load prior workspace context for the ticker before retrieval — see `contracts/memory-load.md`.
- **Structured output frontmatter**: emit the FR-090 block (`key_metrics`, `conclusions`, `facts_count`, `deducted_count`, `views_count`, `citation_count`) per `contracts/output-frontmatter-schema.md`.
- **Snapshot synthesis**: after writing the deliverable, update the two-tier snapshot and classify findings as `[FACT]`/`[DEDUCTED]`/`[VIEW]` — see `contracts/snapshot-synthesis.md`.
- **Session archival**: record the run under `sessions/{YYYY-MM-DD}/` and update `sessions/INDEX.md` per `contracts/session-format.md`.

## Final Summary (TUI)

End the closing chat reply with the summary shape in `contracts/citation-and-memory.md` — Citation Placement Policy item 3: title · key conclusions · key metrics · Executive Summary · **Key Citations** (the headline 5–10 facts, each a clickable `https://agentii.ai/v/{ticker}/{citation_id}/{N}` link), so the user can cmd+click straight to the exact SEC page without opening the file.

## Error Handling

| Failure Mode | Detection | Action | User-Facing Message |
|-------------|-----------|--------|---------------------|
| Missing data | Data API returns empty result set | Return the typed absence and the coverage gap; do not widen the date range | "No data available for {ticker} in the resolved period." |
| Partial data | Data API returns <80% expected records | Proceed with coverage gaps section | "Analysis based on partial data; see Coverage Gaps section." |
| MCP unreachable | Preflight probe fails | Halt with actionable error | "agentii data plane unreachable; check connection." |

**Ownership & insider signals**: `search_institutional_holdings` (top-10 holders + whale portfolios, `direction=accumulating|reducing|new|exited`) and `search_insider_trades` (Form-4 transactions with SEC URLs) are available as signal inputs.
