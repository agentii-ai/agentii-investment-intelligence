---
name: valuation-methods
multi_ticker_semantics: target_with_optional_peers
description: Valuation methods analysis, DCF inputs, comparable multiples, P/E ratio, EV/EBITDA, price to book, valuation assumptions, relative valuation, intrinsic value, fair value estimate
essentials_modes: [analyst-valuation-methods-comparison, comprehensive-valuation-summary-analysis, valuation-assumptions-extraction]
temporal_scope:
 default_quarters: 4
 max_quarters: 8
 description: "Typical lookback: 4 quarters, max: 8"
allowed_tools:
 - search_companies
 - search_xbrl_facts
 - search_documents
 - read_source_outline
 - read_source_deep_outline
 - read_source_pages
 - get_company_financials
 - search_earnings_calendar
 - get_company_profile
 - list_xbrl_concepts
 - search_keyword_in_source
 - search_knowledge_entries
 - get_knowledge_entry
 - search_by_analogue
 - resolve_period
retrieval_scope: unstructured_document_search
min_tool_diversity: 10
---

<!-- analog: initiating-coverage -->

## Preflight

When a request names a period, call `resolve_period(ticker, expression, as_of?)` first and use its fiscal `period_id`; never derive a quarter from the fiscal-calendar month, pass `as_of` for historical analysis, and return a typed absence instead of widening the date range.

Run canonical pre-flight per `contracts/preflight.md`. MCP probe `UNREACHABLE` → stop and report (one wait; no WebSearch/WebFetch or model-memory substitute; `coverage_gap` only when MCP is up).

Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned).
## Triggers

- analyze valuation methods
- run valuation methods analysis
- produce valuation methods report
- valuation methods breakdown
- valuation methods deep dive
- build a valuation methods
- assess valuation methods
- quantify valuation methods
- compare valuation methods across peers
- review valuation methods for
- generate valuation methods on
- valuation methods for investment decision

## Defaults

| Parameter | Default | Notes |
|---|---|---|
| lookback_quarters | 4 | Historical data window — matches `temporal_scope.default_quarters` |
| include_peers | false | Whether to surface a peer comparison block |

## Methodology

### Retrieval Scope

This skill performs unstructured document search at scale (10-K, 10-Q, 8-K filings and earnings call transcripts spanning multiple fiscal periods). The three-layer agent-use-ready retrieval protocol (Document Discovery → Page Map → Deep Read) applies to all unstructured document search at scale.

### Retrieval Strategy

See `contracts/retrieval.md` for the canonical decision tree; skill-specific retrieval detail is in `references/methodology.md`.

**Read before you quote.** A page's `description` is **platform-generated** — it is never the issuer's
words and must never be quoted as the filing's. When a description identifies a relevant page,
`read_source_pages` that page and quote its `page_content`. **The description is a pointer, not a
source**: a citation written from one is the fabricated quote this skill's output standard exists to
prevent (`contracts/retrieval.md` § *Three-Layer Document Protocol*).

### Temporal Scope

Default: 4 fiscal quarters (max 8). Valuation methods: trailing 4 quarters for current multiples and DCF inputs

### Tool Allowlist

See frontmatter `allowed_tools`.

Retrieval layers: `search_documents` discovers the filings; `read_source_outline` gives the page map — **narrow it with `page_from`/`page_to`** on long filings — and `read_source_deep_outline` is the escalation; `search_keyword_in_source` filters before pages are opened; `read_source_pages` is the deep read; `search_xbrl_facts`/`get_company_financials` carry the reported figures behind each multiple; `resolve_period` runs before any period-scoped call.

### Protocol

Step-by-step execution detail is in `references/methodology.md`.

**TIER SHARE Workflow**: For structured valuation method selection and equity research workflow, apply the institutional consensus framework in `references/tier-methodology.md`. SHARE (Select→Historical→Adjust→Range→Evaluate) provides the method-selection logic matching business model to valuation approach. TIER (Target→Identify→Ensure→Review) is the standard equity research workflow, now CFA Institute Level II curriculum (2024).

### Analyst Modes

This skill exposes addressable analysis modes (`--mode=<slug>` / `--modes=<s1>,<s2>` / `--mode=all`; see [Mode syntax](../../../../docs/commands/MODE_SYNTAX.md)). The full mode definitions and their output templates live in `references/modes.md`. The default invocation runs the essentials subset.

**Temporal routing (spec 070).** Call `resolve_period` first; carry `period_id`, `period_role`,
`horizon`. Route on `(form_type, period_id, period_role)`. Actuals: `search_documents` +
`search_xbrl_facts`, reported/lagging. Guidance: `search_documents(ticker,
period_role='guidance')`, projected `target_period_id`, leading. Narrow large sets with
`search_keyword_in_source`. Table: `contracts/retrieval.md`.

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

Write the final deliverable to `{ticker}/{YYYY-MM-DD_HHMM}_valuation-methods_valuation-comparison.md` .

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
| Sector mismatch | Peer sector != target sector | Filter out mismatched peers | "Removed {n} peer(s) due to sector mismatch." |
| Insufficient history | Ticker <3 years on public markets | Downgrade to limited-history profile | "Limited historical data; analysis adjusted accordingly." |
| MCP unreachable | Preflight probe fails | Halt with actionable error | "agentii data plane unreachable; check connection." |
