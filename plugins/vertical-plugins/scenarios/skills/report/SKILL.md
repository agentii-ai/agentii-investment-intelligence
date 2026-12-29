---
name: report
aliases: [synthesize]
description: Professional report and deck generation (spec 072). The skill owns the LLM steps — outline, body, front matter — and calls the deterministic CLI (pack, validate, assemble, render, measure) for the rest. Produces a US-Letter portrait report and/or a 16:9 McKinsey-grade landscape deck from the same thesis evidence, following one of five report types (thematic, tracker, takeaways, market_share, company_lifecycle). `agentii.synthesize` is a deprecated alias for one release; `agentii.deck` is a thin alias for `--format deck`.
role: kit
market_data_stage: none
allowed_tools: []
retrieval_scope: structured_only
---

# agentii.report

One report-type-driven, two-format publication system. The **skill owns narrative
judgment**; the **Python CLI owns deterministic execution**. There is one skill
entry, one evidence layer and one design-token source; the portrait template and
the landscape template are separate files.

## Entry and format

```bash
agentii.report ... --format report|deck|both   # default: report
agentii.deck   ...                              # equivalent to --format deck
agentii.synthesize ...                          # deprecated alias (one release)
```

- `report` with no format produces the portrait report.
- `deck` produces the 16:9 landscape deck.
- `both` produces both; each output is gated independently. A blocked deck does
  not sink the report (exit 5, blocked output named).
- A natural-language request that mentions slides/deck/presentation **without**
  an explicit format must be confirmed before generation. Never infer silently.

## Type declaration (before pack)

`report/report.json`:

```json
{"report_type": "thematic", "format": "report"}
```

If the file is absent the skill asks for one of `thematic`, `tracker`,
`takeaways`, `market_share`, `company_lifecycle`, `approval_forecast`, `counter_consensus` and writes
the file before `pack`. There is **no default type**. Changing the type after the body is final invalidates the
skeleton.

## The loop

```bash
KIT=""
if [ -n "${AGENTII_KIT_ROOT:-}" ] && [ -f "$AGENTII_KIT_ROOT/scripts/report_cli.py" ]; then KIT="$AGENTII_KIT_ROOT"; fi
if [ -z "$KIT" ]; then d="$PWD"; while [ "$d" != "/" ]; do
  [ -f "$d/.claude/agentii-kit/scripts/report_cli.py" ] && { KIT="$d/.claude/agentii-kit"; break; }
  d="$(dirname "$d")"; done; fi
if [ -z "$KIT" ] && [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -f "$CLAUDE_PLUGIN_ROOT/kit/scripts/report_cli.py" ]; then
  KIT="$CLAUDE_PLUGIN_ROOT/kit"; fi
if [ -z "$KIT" ]; then
  for c in "$(cat "$HOME/.claude/skills/.kit-root" 2>/dev/null)" \
           "$(cat "$HOME/.claude/skills/agentii/.kit-root" 2>/dev/null)" \
           "$HOME/.claude/agentii-kit"; do
    [ -n "$c" ] && [ -f "$c/scripts/report_cli.py" ] && { KIT="$c"; break; }
  done
fi
if [ -z "$KIT" ]; then d="$PWD"; while [ "$d" != "/" ]; do
  [ -f "$d/scripts/report_cli.py" ] && { KIT="$d"; break; }; d="$(dirname "$d")"; done; fi
[ -n "$KIT" ] || { echo "agentii kit not found — see contracts/kit-root.md" >&2; exit 1; }

# 1. PACK (deterministic)
python3 "$KIT/scripts/report_cli.py" pack --thesis <thesis-dir> --format <format>

# 2. OUTLINE (LLM) — report/outline.md and/or deck/slide-plan.yaml
#    Report outline: key arguments -> evidence -> **Chapter Plan** -> page plan
#    (every page line names its chapter) -> story line. The chapter plan is what
#    the body's data-chapter ids must match; a page-to-chapter mapping is gated.
#    Deck slide plan: one message per slide, MECE sequence, section mapping,
#    exhibit/evidence reference. No slides without a plan.

# 3. BODY (LLM) — report/body.html and/or deck/body.html
#    Chapters are arguments: a one-sentence conclusion heading, a chapter opener
#    with 2–4 evidence-backed pillars, page-level claim headings, a closing
#    implication. One exhibit per quantitative chapter; number, takeaway,
#    source, units and period. Every exhibit value must appear in the pack or
#    metrics.json; a derived delta/share says "Derived from ..." in the source
#    attribute. No process metadata in reader-facing prose.
#
#    Deck body: one message per content slide. The action title is a one-sentence
#    claim ≤20 words; one <figure class="slide-exhibit" data-exhibit
#    data-exhibit-ref="Exhibit N"> carries the exhibit; the figcaption starts
#    with "Source:" and states units. Use a chart token when the data is a series
#    or a comparison — <div data-chart="kpi_trend" data-spec='{"x":[...],
#    "y":[...],"title":"...","units":"...","source":"..."}'
#    data-height="240"></div> — or a table when the exhibit is a table. Chart
#    kinds: football_field, peer_bars, kpi_trend, scatter, scenario_tree,
#    filing_figure; a trend needs at least three points. The data-spec attribute
#    is single-quoted, so write an apostrophe in a title as &#39;. Read order is
#    title → takeaway → exhibit → source, and every content slide carries the nav
#    band and "N of M" footer.
#
#    Citations (FR-090–FR-095): every citation hyperlink is the full view-page
#    URL copied verbatim from the pack — https://agentii.ai/v/{owner}/{citation_id}/{page}
#    (owner key may be a ticker, CHEMBL…, NDA…, universe, …). Never rebuild a URL
#    from a ticker and citation id, and never use the ticker-less /view?t=… short
#    form. Every exhibit source line and table citation column carries the
#    view-page link for its data surface; a used view-page surface (filings,
#    drug-knowledge card, universe snapshot, …) needs ≥1 link of that class
#    (citation-coverage gate). The assembler injects the "View pages / Sources"
#    appendix before the disclaimer — never author it. Deck: every exhibit slide
#    figcaption carries a pack-backed view-page link; the assembler adds the
#    sources appendix slide before the disclaimer slide.

# 4. FRONT MATTER (LLM, LAST) — report/front-matter.json and/or deck/front-matter.json
#    Lede ≤90 words; 3–5 Key Takeaways ≤30 words each, each anchored to a stable
#    id (`chapter:<id>`, `exhibit:<n>`, `heading:<id>`); optional What's Changed.
#    The body hash is recorded before this step; a body edit makes it stale.

# 5. VALIDATE + ASSEMBLE + RENDER (deterministic)
python3 "$KIT/scripts/report_cli.py" validate --thesis <thesis-dir> --artifact report|deck
python3 "$KIT/scripts/report_cli.py" assemble --thesis <thesis-dir> --format <format>
python3 "$KIT/scripts/report_cli.py" render   --thesis <thesis-dir> --format <format> --keep-pdf --verify

# 6. OPTIMIZE (required, not optional): read the rendered page PNGs and fix
#    visual defects before delivery. A report that was never visually reviewed
#    is not delivered.
```

## Deliverables

Portrait: `<thesis>/thesis-report.html` + `thesis-report.pdf`.
Landscape: `<thesis>/deck-report.html` + `deck-report.pdf`.
Manifests: `report/manifest.json`, `deck/manifest.json`.

## Report type playbooks

Each type declares its skeleton, methods, data surfaces, exhibit floor, page
budget and deck variant in `report-types/<id>.yaml`; the authoring checklist is
one of:

- `references/thematic-playbook.md`
- `references/tracker-playbook.md`
- `references/takeaways-playbook.md`
- `references/market-share-playbook.md`
- `references/company-lifecycle-playbook.md`
- `references/approval-forecast-playbook.md`
- `references/counter-consensus-playbook.md`

Read the playbook for the declared type before authoring. The registry is the
single source of truth; this file does not restate its skeletons.

## Hard rules (the assembler gates them)

1. Cover page 1: two columns at the golden ratio (left editorial, right
   metadata), no decorative motif, logo or wordmark, contents on page 2 for
   reports ≥8 pages.
2. Front matter is authored last; every Key Takeaway is anchored; no number in
   the summary may be absent from the body.
3. Chapter headings are one-sentence conclusions; 2–4 pillars per chapter; each
   pillar cites resolvable evidence; no raw retrieval dumps; no process
   metadata in reader-facing prose.
4. Exhibits are numbered, captioned with a takeaway (not a label), and carry
   source, units and period. A quantitative chapter has ≥1 exhibit; `thematic`
   has ≥3.
5. The report is a single offline HTML file; all images are base64. No external
   CSS/JS/font/image.
6. The delivered PDF is produced by the kit renderer (US Letter; 16:9 for the
   deck). An A4 or Safari-produced PDF is a delivery failure.
7. The 058 blocking/scored readability tiers remain in force; the author records
   the score in `report/readability.json` and an unexplained regression is
   refused.
8. Citations are full `agentii.ai/v/{owner}/{citation_id}/{page}` view-page URLs
   copied verbatim from the pack — across every registered class (document
   citations, drug-knowledge cards `CHEMBL…/med1`, universe snapshots
   `universe/drugsN|devicesN`, and any later-registered class). Never rebuild a
   URL, never use the `/view?t=…` short form, never substitute an external link.
   Every exhibit source line carries one; a used surface's class needs ≥1 link;
   the assembler injects the View pages / Sources appendix before the disclaimer
   (and the sources appendix slide before the deck disclaimer slide).

## Regeneration discipline

The assembled output embeds `sources_hash`, the body/front-matter hashes, the
template and design-token versions, and the type/registry versions. `converge`
flags `stale-front-matter`, `stale-sources`, `stale-template` or a registry
change. Re-run the affected step; never hand-edit the assembled HTML.

## Preflight

Run canonical pre-flight per `contracts/preflight.md`. MCP probe `UNREACHABLE` → stop and report (one wait; no WebSearch/WebFetch or model-memory substitute; `coverage_gap` only when MCP is up).

## Error Handling

See `contracts/error-handling-template.md` — MCP probe `UNREACHABLE` → stop and report; never substitute WebSearch/WebFetch or model memory for agentii data; `coverage_gap` only when MCP is up and a source is missing.
