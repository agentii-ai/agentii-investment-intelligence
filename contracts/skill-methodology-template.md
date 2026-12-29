# Skill Methodology Template (v1.0)

Canonical `## Methodology` subsection structure for every `SKILL.md` All 5 subsections are required and CI-validated (scripts/check.py Check 22). Consumed by `scripts/port-dimension-prompts.py` for auto-generation.

## Required Subsections

### 1. Retrieval Scope

States which branch applies:

- **Three-layer protocol applies** (default): this skill performs unstructured document search at scale (candidate document set > 1 filing or > 50 pages). Must encode Layer 1→2→2.5→3 in the Protocol subsection below.
- **`retrieval_scope: structured_only`**: uses only `search_xbrl_facts` / `get_company_financials` / `search_earnings_calendar` — no unstructured document search.
- **`retrieval_scope: single_document`**: user or prior context already identifies the exact document.
- **`retrieval_scope: simple_lookup`**: uses only profile/entity metadata tools.

### 2. Retrieval Strategy

References the retrieval strategy decision tree and declares which of the 4 branches this skill follows:

1. **(a) Structured Data Query** — `search_xbrl_facts` with optional `list_xbrl_concepts` pre-condition for concept discovery.
2. **(b) Multi-Period Unstructured Query** — `search_cross_period` with parallel `period-search-subagent` instances.
3. **(c) Single-Period / Single-Document Query** — direct `read_source_outline` → `read_source_pages`.
4. **(d) Simple Lookup** — `get_company_profile` / `search_earnings_calendar` / `get_entity_knowledge`.

### 3. Temporal Scope

Restates the `temporal_scope` YAML frontmatter block:

- `default_quarters`: number of fiscal quarters searched by default when user does not specify `--lookback=`.
- `max_quarters`: absolute ceiling for `search_cross_period` period list construction.
- `description`: human-readable rationale for why this lookback is appropriate for the analysis.

### 4. Tool Allowlist

Restates the `allowed_tools` YAML frontmatter list with a one-line justification per tool:

- Each tool name matches a canonical MCP surface entry ( + ).
- Office-plane tools (`xlsx.*`, `pptx.*`) only in `models-and-pitches` skills.
- `retrieval_scope: structured_only` skills exclude document-retrieval tools.

### 5. Protocol

Step-by-step numbered procedure (modeled on `himself65/finance-skills` pattern):

1. **Pre-retrieval** (if a period is named): call `resolve_period(ticker, expression, as_of?)` first; use the fiscal `period_id` on every later call. `get_company_fiscal_calendar` supplies declared periods and gaps, never a month-derived quarter.
2. **Concept discovery** (if structured query with unfamiliar concept): call `list_xbrl_concepts(query=<term>, ticker=<T>)`.
3. **Retrieval**: follow the three-layer protocol if applicable:
 - Layer 1: `search_documents` / `search_sec_filings` to discover candidate filings.
 - Layer 2: `read_source_outline` to scan page-level metadata and identify relevant pages.
 - Layer 2.5 (optional): `search_keyword_in_source` to keyword-filter large documents.
 - Layer 3: `read_source_pages` to deep-read only selected pages.
4. **Multi-period** (if applicable): use `search_cross_period` with parallel `period-search-subagent` instances.
5. **Evidence-pack handoff**: produce `evidence-pack.json` + `evidence-digest.md`

## Production Reality

The Neon production database and `api.agentii.ai` REST/MCP surfaces are LIVE and AUTHORITATIVE as of 2026-05-25. Every skill MUST treat the following as ground truth and call the pre-flight (`get_company_fiscal_calendar/{ticker}` then `get_ticker_coverage/{ticker}`) BEFORE any retrieval planning:

- 4.17M `gold.xbrl_facts` (with `is_primary` partial index)
- 95,857 `pipeline.src_documents` / 3,036,552 `pipeline.src_silver_pages` (measured 2026-09-23, whole table — this line said 51,089 and "100% non-null `description`", a coverage claim that is unreachable and was never measured); `secondary_labels` is GIN-indexed
- 1.34M `pipeline.src_silver_pages` covering ALL 5 SEC form types (8-K/10-K/10-Q/6-K/20-F) PLUS earnings call transcripts (`form_type=earnings_call_transcript`, citation prefix `ect<N>`)
- 75,967 `pipeline.earnings_calendar` rows
- 142 `gold.launch_ticker_registry` tickers at 100% processing

Do NOT plan for missing data outside this scope without first calling the pre-flight.

## XBRL Retrieval

`search_xbrl_facts` returns `source_authority` (integer 0–3: 3=10-K/20-F, 2=10-Q, 1=8-K/6-K) and `is_primary` (boolean, partitioned per namespace) on every row.

- The API defaults to `WHERE is_primary = true` — dedup is per (ticker, namespace, concept, period). Dual-filers can have a primary per namespace (us-gaap / ifrs-full); pass `namespace` explicitly.
- Skills MAY surface `source_authority` in deliverables for fact-provenance transparency.
- Skills MUST NOT re-implement client-side dedup logic — this is now an API-side concern.
- The `?include_all_sources=true` flag is reserved for audit-xls and reconciliation workflows; do NOT pass it from analytical skills.

## Layer 2 Page Discovery

Skills performing unstructured document search at scale MUST follow the three-layer retrieval protocol per `retrieval.md`. The Layer 2 page-relevance scoring contract:

- Score pages using BOTH `description` (semantic match) AND `keywords` (entity match).
- Prefer pages with high keyword density for the dimension's analytical focus (e.g., `business-model` skill prefers pages whose keywords contain product/segment/channel terms).
- Use the `dense` outline format by default: `{ticker} {citation_id} page<N>: <description> [keywords: <kw1>, ...]`.
- Use the `dense_keywords_only` opt-in format (`?format=dense_keywords_only`, **measured 45.4% smaller** — spec 062 `T030`) for budget-constrained skills.
- **Bare `page_no` integers are forbidden in any LLM-facing output** — always write the page as the notation `{ticker} {citation_id} page<N>`. **This is a RETRIEVAL notation, not the citation format**: a citation that appears in a deliverable is the clickable link defined in **§ Citation Link Format** below. The two were read as one rule until 2026-09-25 (spec 062 `T084`), and a reader who took this line for the citation format produced a deliverable whose facts carried no clickable link.

## Page Labels JSONB Contract

`pipeline.src_silver_pages.labels` is ONE JSONB column merging the LLM-extracted `general` label set AND every `labels_*` silver-layer folder set. Canonical shape:

```json
{
 "general": {
 "description": "<platform-generated page summary, ~200 chars>",   // + "description_provenance": "platform_summary"
 "keywords": ["entity", "term", "..."],
 "category": "<page category>"
 },
 "financial_results": { "...": "..." },
 "guidance": { "...": "..." },
 "...": "..."
}
```

- Skills MUST read `labels->>'general'->>'description'` and `labels->>'general'->>'keywords'` as the primary page-relevance signal.
- Secondary labels under other top-level keys are dimension-specific (e.g., a financial-results-focused skill may also read `labels->>'financial_results'->>'reported_period'`).
- The `general` set is populated on **95.7%** of 3,036,552 silver-page rows (2,907,053, measured 2026-09-23); secondary `labels_*` sets appear in subsets per the dimension match.

## Output File

Every skill MUST write its final deliverable to the user's workspace as a markdown file using the canonical naming convention:

```
{ticker}/{YYYY-MM-DD_HHMM}_{skill_name}_{affix}.md
```

Where:
- `{ticker}` — uppercase issuer ticker (creates a per-issuer subdirectory).
- `{YYYY-MM-DD_HHMM}` — ISO-style date + 24-hour time stamp (chronological sort).
- `{skill_name}` — the skill's `name` from YAML frontmatter (e.g., `business-model`, `recent-quarter`, `competitive`).
- `{affix}` — short descriptive slug capturing the analysis focus (e.g., `product-line-decomp`, `margin-drivers`, `peer-comparison`, `drug-pipeline`).

**Examples**:

- `LLY/2026-05-25_1430_business-model_product-line-decomp.md`
- `NVDA/2026-05-25_1545_recent-quarter_revenue-breakdown.md`
- `AAPL/2026-05-25_1700_competitive_peer-positioning.md`

**Workspace path semantics**: the path is RELATIVE to the agent's invocation cwd, NOT to any plugin install directory. Skills MUST NOT write under absolute system paths.

The skill's `## Output Structure` section MUST specify the affix template and the section ordering of the deliverable. Citation density: ≥1 citation per 200 words, counted over the clickable links defined in **§ Citation Link Format** below — the density applies to *those links* (as `:262` of this file already states), not to a bare `page<N>` notation.

### Multi-Ticker Output Convention

Skills producing output covering multiple tickers MUST use shared directories:

- **`_cross/{descriptive-slug}_{YYYY-MM-DD_HHMM}_{skill}_{affix}.md`** — for peer-comparison and cross-company analyses (e.g., `_cross/LLY-vs-peers_2026-06-03_comps_peer-comparison.md`).
- **`_sector/{sector_name}/{YYYY-MM-DD_HHMM}_{skill}_{affix}.md`** — for pure sector/thematic analyses with no primary ticker (e.g., `_sector/pharma/2026-06-03_sector-overview.md`). Sector names are lowercase-hyphenated.

YAML frontmatter uses `tickers: [LLY, NVO, PFE]` (plural array) for multi-ticker files vs `ticker: LLY` (singular) for single-ticker. Exactly one of `ticker` or `tickers` MUST be present — never both. Skills producing multi-ticker output: `comps-analysis`, `competitive-landscape`, `sector-overview`, and any skill invoked with `--peers=<T1>,<T2>`.

## agentii.md Append Protocol

As the FINAL mandatory action after writing the output file, every skill MUST append a structured YAML frontmatter block to `agentii.md` at the workspace root:

```yaml
---
ticker: LLY
date: 2026-06-03
skill: recent-quarter
output_file: LLY/2026-06-03_1430_recent-quarter_consolidated-p-and-l.md
key_conclusions: Q1 2026 revenue $18.5B (+12% QoQ), EPS $2.34 beat consensus by 4%.
---
```

- If `agentii.md` does not exist, create it with a `# Project Memory Index` heading.
- Entries are APPEND-ONLY — never modify or delete existing entries.
- Multi-ticker outputs use `tickers: [LLY, NVO]` instead of `ticker: LLY`.
- The agent auto-reads `agentii.md` on session start for memory discovery .

## Two-Tier Output Model

Skills MUST follow a two-tier output model:

**Tier 1 — Raw Analysis**: Per-skill output files in `{ticker}/` (or `_cross/`, `_sector/`) Detailed, citation-dense, full methodology. These are the evidence.

**Tier 2 — Curated Snapshots**: After completing a run for a ticker, the agent MUST synthesize or update the snapshot at `snapshots/{ticker}/{YYYY-MM-DD}_{semantic-slug}.md` — the date orders, the slug says what the snapshot is about (`thesis` when it covers the whole thesis, `guidance-cut` / `margin-bridge` when it does not). The snapshot:
- Distills conclusions across all skills run in the session.
- Flags changes from the prior snapshot (if one exists) with a "## Changes from Prior Snapshot" section.
- References the prior snapshot's path for audit trail continuity.
- Updates `agentii.md` with the new `snapshot_ref` field.

Snapshots are cumulative — each references the prior one, forming an audit trail of evolving investment beliefs.

## FACT/DEDUCTED/VIEW Classification Taxonomy

Every claim in a Tier 2 snapshot MUST be classified into exactly one of three categories:

| Badge | Meaning | Example |
|-------|---------|---------|
| `**[FACT]**` | Verifiable from SEC filings | "Q1 2026 revenue was $18.5B (10-Q, page12)" |
| `**[DEDUCTED]**` | Direct logical/mathematical deduction from facts | "QoQ revenue growth = +12% ($16.5B → $18.5B)" |
| `**[VIEW]**` | Subjective assessment, opinion, synthesis | "GLP-1 pipeline undervalued relative to $100B TAM" |

The inline badge format is `**[FACT]**`, `**[DEDUCTED]**`, `**[VIEW]**` placed at the beginning of each claim. Every snapshot MUST include a summary table:

```markdown
| Category | Count | % |
|----------|-------|---|
| [FACT] | 12 | 52% |
| [DEDUCTED] | 8 | 35% |
| [VIEW] | 3 | 13% |
| **Total** | **23** | 100% |
```

## Workspace style.md Override Check

During pre-flight, the agent MUST check for `./style.md` in the workspace root. If found, parse override fields and apply them:

| Override | Effect |
|----------|--------|
| `default_lookback_quarters: 12` | Override skill's temporal scope default |
| `reporting_currency: EUR` | Prefer EUR over USD for non-US companies |
| `sector_focus: pharma` | Limit analysis to specified sectors |
| `output_verbosity: comprehensive` | concise / standard / comprehensive |
| `peer_universe: [NVO, PFE, MRK]` | Default peer list for comps analysis |

Precedence: workspace `style.md` > package `style.md` > skill defaults.

## Agent Call Tracing

Every skill's `## Preflight` section MUST carry the agent call tracing instruction, and MUST NOT inline
the full tracing block: a **one-line pointer** is the shape, and it must state the carry. The canonical
text lives in the agent system prompt
(`plugins/agent-plugins/agentii-equity-agent/agents/agentii-equity-agent.md`); the mechanism is in
`contracts/x-agentii-trace-header.md` and `contracts/x-agentii-trace-delivery.md`.

The line every skill's `## Preflight` must contain — the v1.1 lifecycle in one sentence (2026-09-23): the
run id is minted once at `initialize`, arrives as `_run_id` in every tool result, and is **carried by the
caller** on every subsequent call, which also names `agent` and — when it was spawned — `parent`.

```
Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned).
```

**CI validation**: `scripts/check.py` Check 18 verifies that every committed SKILL.md `## Preflight`
carries that instruction — the `_run_id` carry, not merely the header's name — and that no Preflight
block and no canonical source teaches the retired v1.0 claim (that the server
supplies `run_id`, `depth` and `user_id` to a call: FR-131, D-22, removed).

## Scenario Analysis Cross-Cutting Mode

Scenario Analysis is a cross-cutting mode (`--mode=scenario`) available to ALL valuation skills. NOT a standalone skill — it wraps existing valuation outputs.

**Framework**: (1) identify 2-4 key value drivers from prior analyses (YAML frontmatter per FR-106) and MD&A narrative. (2) Construct Bear/Base/Bull scenarios with probabilities summing to 100%. (3) Run underlying valuation for each scenario. (4) Compute probability-weighted expected value: Σ(Scenario_Value × Probability). (5) Rank key drivers by value impact. (6) Assign conviction: High (narrow spread), Medium, Low (wide spread).

**Skill entry**: every valuation skill's `## Protocol` section MUST include: `**Scenario mode (--mode=scenario)**: constructs Bear/Base/Bull probability-weighted valuation. See contracts/skill-methodology-template.md for the framework.`

## Citation Link Format

When citing specific pages from SEC filings, skills MUST generate clickable citation links. The preferred format is the path-based short URL:

```
[📄 {ticker} {form_type} p.{N}](https://agentii.ai/v/{ticker}/{citation_id}/{N})
```

**Example**: `[📄 LLY 8-K p.19](https://agentii.ai/v/LLY/sec129/19)`

**URL format specification**:
- `{ticker}` (required) — uppercase issuer ticker, position 1 in path, e.g., `LLY`
- `{citation_id}` (required) — filing citation ID, position 2 in path, e.g., `sec129`
- `{N}` (optional) — bare page number, position 3 in path, e.g., `19`; auto-normalized to `page19` by the server. When omitted (e.g., `/v/LLY/sec129`), the viewer scrolls to the document top.

**Legacy query-param format** (backward compatible, still accepted):
```
[📄 {ticker} {form_type} p.{N}](https://agentii.ai/v/{ticker}/{citation_id}/{N})
```
Short query param aliases (`t=`, `c=`, `p=`) are also accepted: `agentii.ai/view?t=LLY&c=sec129&p=19`

**Token efficiency**: The path-based format uses ~7 tokens vs ~18 for the legacy query-param format (~61% savings). For a 50-citation report, this saves ~550 tokens.

**Portal behavior**: The `agentii.ai/v/{ticker}/{citation_id}/{N}` route ( Phase D) issues a redirect to `api.agentii.ai/v1/view_document/{ticker}/{citation_id}?page_no=page{N}`, which resolves the document via `pipeline.src_documents JOIN pipeline.sec_filings`, fetches the `combined.htm` from R2 cloud storage (bronze disk fallback), finds the `<!-- PAGE_MARKER:{citation_id}_{page_no}_START -->` marker, injects a sidebar with page navigation, and scrolls the browser to that page position. The view_document endpoint is public (no auth required).

**Link rendering**: In iTerm2 and macOS Terminal, URLs are highlighted and Cmd+Click opens them in the default browser. All citation links in output files and evidence-pack entries MUST use this format. The citation density requirement (≥1 citation per 200 words) applies to these links — each distinct page reference counts as one citation.

## CI Validation

`scripts/check.py` Check 22 validates that every committed `SKILL.md` contains all 5 required subsections under `## Methodology` in order. Violations fail the build.

Additional production-grounded checks :
- Check 28 : no `skills/*/SKILL.md` outside the flat `skills/<name>/SKILL.md` layout (FR-E08(a)).
- Check 29 (, optional): every skill `## Output Structure` section MUST mention the `{ticker}/{YYYY-MM-DD_HHMM}_{skill_name}_{affix}.md` template path.
- Check 30 (, optional): no bare-integer `page_no` references in `## Methodology` examples — only `{ticker} {citation_id} page<N>` format.
