---
name: business-model
multi_ticker_semantics: target_with_optional_peers
description: Business model classification, business model analysis, structural analysis of how a company makes money, product offering decomposition, distribution channel analysis, customer segment analysis, revenue model identification, market sizing TAM SAM SOM, competitive positioning, business unit performance, management team & leadership analysis, what does the company sell, how does the company go to market, business model type platform service product, channel mix direct vs indirect, revenue concentration risk, CEO CFO executive backgrounds and changes
essentials_modes: [business-model-classification, distribution-channel-analysis, revenue-composition-and-concentration]
temporal_scope:
 default_quarters: 4
 max_quarters: 8
 description: "Structural analysis over a trailing 4 fiscal quarters (latest 10-K + trailing 10-Qs); max 8 for channel-mix or management-evolution windows. A single-quarter snapshot is INSUFFICIENT for business-model classification."
allowed_tools:
 - search_companies
 - search_xbrl_facts
 - search_documents
 - search_sec_filings
 - read_source_outline
 - read_source_deep_outline
 - read_source_pages
 - search_keyword_in_source
 - get_company_financials
 - get_company_profile
 - get_company_fiscal_calendar
 - get_ticker_coverage
 - list_xbrl_concepts
 - search_cross_period
 - batch_search
 - search_knowledge_entries
 - get_knowledge_entry
 - search_by_analogue
 - resolve_period
retrieval_scope: unstructured_document_search
min_tool_diversity: 9
---

<!-- analog: equity-research-core/business-model -->

## Preflight

When a request names a period, call `resolve_period(ticker, expression, as_of?)` first and use its fiscal `period_id`; never derive a quarter from the fiscal-calendar month, pass `as_of` for historical analysis, and return a typed absence instead of widening the date range.

Run canonical pre-flight per `contracts/preflight.md`.

Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned).
## Triggers

- analyze the business model of {ticker}
- run business model analysis on {ticker}
- decompose the business model of {ticker}
- what does {ticker} sell and how does it make money
- classify the business model type of {ticker}
- analyze {ticker} product offerings and distribution channels
- assess {ticker} revenue composition and concentration risk
- evaluate {ticker} TAM SAM SOM and market positioning
- analyze {ticker} management team and leadership changes
- review {ticker} go-to-market strategy
- breakdown {ticker} customer segments and distribution model
- structural analysis of {ticker}
- business unit performance analysis for {ticker}
- competitive positioning of {ticker}

## Defaults

| Parameter | Default | Notes |
|---|---|---|
| lookback_quarters | 4 | Trailing 4 fiscal quarters (latest 10-K + trailing 10-Qs); a single-quarter snapshot is INSUFFICIENT for business-model classification |
| include_management_changes | true | Whether to surface leadership-change analysis (mode 1_5) |
| include_market_sizing | true | Whether to surface TAM/SAM/SOM (mode 1_4) |
| peer_set | none | Business-model analysis is single-issuer by default; peers are added by `/agentii:competitive` |

## Production Grounding

Production data-plane grounding (scale, locators) is in `references/methodology.md`.

## Data Source Priority (mandatory order)

See `references/methodology.md` § Data Source Priority: XBRL first, SEC filings second, web search last
resort and flagged in Coverage Gaps.

## Methodology

### 1. Retrieval Scope

This skill performs **unstructured document search at scale** (10-K/10-Q/8-K and transcripts) under the
three-layer protocol; foreign issuers use 20-F/6-K.

### 2. Retrieval Strategy

See `contracts/retrieval.md` for the canonical decision tree; skill-specific retrieval detail is in `references/methodology.md`.

**Read before you quote.** A page `description` is platform-generated, never the issuer's words; read
the page and quote its `page_content` (`contracts/retrieval.md`).

### 3. Temporal Scope

Default: 4 fiscal quarters (max 8). A single-quarter snapshot is INSUFFICIENT for business-model classification — use the latest 10-K (annual) plus trailing 10-Qs. Extend the window when explicitly tracking channel-mix evolution (mode 1_2 default 12 quarters) or management changes (mode 1_5 default 4 quarters).

### 4. Tool Allowlist

See frontmatter `allowed_tools`.

Retrieval: `search_documents`/`search_sec_filings` for discovery; `read_source_outline` (narrow with `page_from`/`page_to`) → `read_source_deep_outline`; `search_keyword_in_source`; `search_cross_period`; `search_xbrl_facts`/`get_company_financials`; `get_company_fiscal_calendar`; `resolve_period` first.

- `search_companies`, `get_company_profile` — issuer resolution and sector classification.
- `search_xbrl_facts`, `list_xbrl_concepts`, `get_company_financials` — segment-level P&L and revenue concentration metrics.
- `search_documents`, `search_sec_filings` — Layer 1 document discovery (with `secondary_labels` filter).
- `read_source_outline`, `read_source_pages`, `search_keyword_in_source` — Layer 2/3 deep read for business-overview pages.
- `get_company_fiscal_calendar`, `get_ticker_coverage` — pre-flight (mandatory first step).

### 5. Protocol

Step-by-step execution detail is in `references/methodology.md`.

**Moat Assessment**: apply the Sustainable Value Creation framework and 67-item checklist in
`references/moat-methodology.md`; high current ROIC in a rapid-mean-reversion industry is not a moat.

**Temporal routing (spec 070).** Call `resolve_period` first; carry `period_id`, `period_role`,
`horizon`. Route on `(form_type, period_id, period_role)`. Actuals: `search_documents` +
`search_xbrl_facts`, reported/lagging. Guidance: `search_documents(ticker,
period_role='guidance')`, projected `target_period_id`, leading. Narrow large sets with
`search_keyword_in_source`. Table: `contracts/retrieval.md`.

## Modes (5 — structural equity analysis)

This skill delivers analyst-grade output via 5 addressable mode(s); invoke with `--mode=<slug>` / `--modes=<slug1>,<slug2>` / `--mode=all` (see [Mode syntax](../../../../docs/commands/MODE_SYNTAX.md). The default invocation (no flag) runs the `essentials_modes` subset declared in this skill's frontmatter.

### Analyst Modes

This skill exposes addressable analysis modes (`--mode=<slug>` / `--modes=<s1>,<s2>` / `--mode=all`; see [Mode syntax](../../../../docs/commands/MODE_SYNTAX.md)). The full mode definitions and their output templates live in `references/modes.md`. The default invocation runs the essentials subset.

## Tool Fallbacks

Per-tool failure modes and fallback actions are tabulated in `references/tool-fallbacks.md`.

## Output File

**Deterministic gate (spec 067).** Before writing the deliverable, resolve the kit root
(`contracts/kit-root.md`) and run the gate:

```bash
# --- resolve the agentii kit root (contracts/kit-root.md) ---
KIT=""
for c in "${AGENTII_KIT_ROOT:-}" \
         "$(cat "$HOME/.claude/skills/agentii/.kit-root" 2>/dev/null)" \
         "${CLAUDE_PLUGIN_ROOT:-}"; do
  [ -n "$c" ] && [ -f "$c/scripts/agentii_cmd.py" ] && { KIT="$c"; break; }
done
if [ -z "$KIT" ]; then
  d="$PWD"
  while [ "$d" != "/" ]; do
    [ -f "$d/scripts/agentii_cmd.py" ] && { KIT="$d"; break; }
    d="$(dirname "$d")"
  done
fi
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

Write the final deliverable to `{ticker}/{YYYY-MM-DD_HHMM}_business-model_{affix}.md`.

**Output Directory Rule**: write to the bare uppercase `{ticker}/`; never a skill- or dimension-suffixed
directory. The skill name appears only in the filename.

## Output Structure

The deliverable is a structured markdown report written to the path in `## Output File`. Full section-by-section template (headings, tables, and field definitions) lives in `references/output-structure.md`. Required elements:

1. **Executive Summary** — headline conclusions (≤200 words).
2. **Core analysis sections** — per this skill's methodology and analyst modes.
3. **Data classification** — tag findings `[FACT]` / `[DEDUCTED]` / `[VIEW]` per `contracts/snapshot-synthesis.md`.
4. **Coverage Gaps & Citations** — coverage gaps are required; inline `/v/` citations are the citation surface (immediately after each fact). A bottom roll-up index is optional, and where kept it must not repeat a link the prose already carries.
5. **Output frontmatter** — emit the FR-090 structured block per `contracts/output-frontmatter-schema.md`.

**Citations & memory**: follow `contracts/citation-and-memory.md` — ≥1 citation per 200 words; every material fact, table row, and metric is immediately followed by its inline clickable `https://agentii.ai/v/{ticker}/{citation_id}/{N}` link; citations belong inline, a bottom roll-up index is optional and never a repeat of a link already given; the closing TUI reply includes a compact **Key Citations** list (headline 5–10 facts) of clickable `/v/` URLs; and append the run to `agentii.md` per `contracts/agentii-md-schema.md`.

## Memory & Snapshot

- **Memory load** (pre-flight): load prior workspace context for the ticker before retrieval — see `contracts/memory-load.md`.
- **Structured output frontmatter**: emit the FR-090 block (`key_metrics`, `conclusions`, `facts_count`, `deducted_count`, `views_count`, `citation_count`) per `contracts/output-frontmatter-schema.md`.
- **Snapshot synthesis**: after writing the deliverable, update the two-tier snapshot and classify findings as `[FACT]`/`[DEDUCTED]`/`[VIEW]` — see `contracts/snapshot-synthesis.md`.
- **Session archival**: record the run under `sessions/{YYYY-MM-DD}/` and update `sessions/INDEX.md` per `contracts/session-format.md`.

## Final Summary (TUI)

End the closing chat reply with the summary shape in `contracts/citation-and-memory.md` — Citation Placement Policy item 3: title · key conclusions · key metrics · Executive Summary · **Key Citations** (the headline 5–10 facts, each a clickable `https://agentii.ai/v/{ticker}/{citation_id}/{N}` link), so the user can cmd+click straight to the exact SEC page without opening the file.

## Error Handling

| Failure Mode | Detection | Action | User-Facing Message |
|---|---|---|---|
| Missing data | Data API returns empty result set | Widen date range and retry once | "No data available for {ticker} in requested window." |
| Partial data | Data API returns <80% expected records | Proceed with coverage gaps section | "Analysis based on partial data; see Coverage Gaps section." |
| Foreign issuer | `form_type=["10-K"]` empty | Retry with `form_type=["20-F"]` for annual + `form_type=["6-K"]` for material events | "Foreign issuer; using 20-F + 6-K instead of 10-K + 8-K." |
| Insufficient history | Ticker <3 years on public markets | Downgrade to limited-history profile (skip channel-mix evolution) | "Limited historical data; mode 1_2 channel-mix trend skipped." |
| MCP unreachable | Preflight probe fails | Halt with actionable error | "agentii data plane unreachable; check connection." |
