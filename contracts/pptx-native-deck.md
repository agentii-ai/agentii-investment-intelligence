# Contract — Native PPTX deck (073)

**Status**: normative · **Spec**: FR-070–FR-092, FR-099, FR-150–FR-157 · **Builder**: `scripts/office/pptx_build.py`

A 073 deck is a **native, editable PowerPoint file**, not a PDF and not a screenshot gallery. It follows 072's argument grammar and graphic design, uses 072's design tokens through a deterministic 4/3 mapping, and every figure binds to a workbook cell/named range or a citation.

## 1. Canvas and theme

- **13.333 × 7.5 in (960 × 540 pt)**, PowerPoint's standard 16:9 canvas.
- Every 072 deck value is scaled by **4/3** (720×405 pt → 960×540 pt; 10×5.625 in → 13.333×7.5 in). CSS px padding at 96 dpi (26/34/30 px) becomes 26/34/30 pt on the PPTX canvas.
- The theme (`ppt/theme/theme1.xml`), slide master and layouts are generated from `design-tokens.json` v1.2.0: theme colour slots, major/minor fonts, font substitutions and chart palette. No ad-hoc colour, font or type size is allowed; every style resolves to a token.
- The design gate normalizes the 072 render (720×405) and the 073 render (960×540) to a common width for the side-by-side.

## 2. Slide kinds and anatomy

| Kind | Required content | Exemptions |
|---|---|---|
| `cover` | Title, one-line subtitle, type badge, date, primary ticker identity (logo/wordmark + tickers), publisher contact, one-line compliance notice | no nav band, no exhibit |
| `executive_summary` | Governing thought + 3–4 pillars, each traceable to a section | no exhibit required |
| `divider` | Section conclusion (one sentence), section number/name | no exhibit |
| `content` | One-sentence action title ≤20 words (≤12 for `pitch-deck`); one native exhibit; takeaway; source line; binding(s) | must have an exhibit and a source |
| `appendix` | Supporting material, definitions, method notes | no exhibit required |
| `disclaimer` | Full canonical disclaimer; final slide | no exhibit, no section |

Every slide after the cover carries the **navigation band** (deck title / current section / slide number), a source line on exhibit slides, and a page number footer (`N of M`). The cover carries the one-line compliance notice; the disclaimer is final.

**Pitch-deck extension (v2.2).** For `pitch-deck`, every `content` slide additionally declares a normative `archetype` from `title_thesis`, `company_snapshot`, `industry_context`, `business_overview`, `pillar`, `catalyst`, `valuation`, `financials`, `risk_rebuttal`, `returns_ask`, `comparison`, `other`, and MAY declare `content_blocks` (`bullets`/`table`/`chart`/`diagram`/`kpi_cards`/`timeline`). Cover, divider, appendix and disclaimer remain `kind`-typed and are exempt. A content slide may carry several exhibits; exactly one is the primary `exhibit_ref`, and the source line and per-figure trace cover every exhibit. `key_message` is the existing `message`; `data_refs` is the existing `evidence_refs`. The normative skeleton, the duration budget (8–12 slides per ten minutes) and the structural argument gates are `pitch-skeleton` / `pitch-argument` in `office-gates.md`; the pitch rubric is advisory. A pitch content title is at most **12 words**. `content_blocks` are rendered natively: `kpi_cards` becomes a native card grid, `timeline` a native event line, `diagram` a native flow, and `bullets` native cards; a `kpi_cards`/`timeline`/`diagram` block may be the page's exhibit when no table or chart is declared, while `bullets` alone is not an exhibit. `title_thesis` may carry `consensus_contrast`; `valuation` may carry `valuation_method` and `assumptions`; a catalyst block carries `catalyst_type`, `observable_event` and `horizon`; a risk block may carry `severity` 1–5.

## 3. Native objects

- **Text**: native text boxes/placeholders; no text baked into images. Titles, takeaway, source, footer and nav band are native runs.
- **Tables**: native PowerPoint tables with header and total rows, institutional number formats, no merged-cell screenshots.
- **Charts**: native PowerPoint charts bound to workbook named ranges/cells or embedded series; chart title, axis labels, units and source. The chart shape name is the chart id, so model→deck sync can find and replace its native series data. `waterfall` is rendered as a native stacked-column waterfall with a hidden base series (the same construction as the Excel writer); `combo` is not a PowerPoint chart type and is refused rather than silently mapped. Images are allowed only for a chart type PowerPoint cannot express natively (e.g. Sankey/network), declared with `image_exception` + a workspace-relative `image_path` and `native: false`.
- **Notes**: native speaker notes, separate from the canvas, covering every content slide. Each slide's notes carry the model/citation trace for its figures; model wiring never appears on the slide canvas.
- **Footer/logo/slide number**: on the layout, not hand-placed on each slide.
- **Placeholder policy**: house templates expose native title placeholders and a body placeholder on the `content` layout, and the kernel fills the title; a supplied firm template additionally opts into body-placeholder filling. The takeaway strip and every exhibit are native, individually editable shapes, so a house deck is not limited to a single body text box.

## 4. Templates and precedence

- **House decks** `templates/office/decks/house-*-deck.pptx` are generated from the tokens and registered (`house-pitch-deck`, `house-research-deck`, `house-ic-deck`, `house-sector-deck`, `house-valuation-deck`); the registered house deck for the request is used when no template is supplied.
- **Firm template** (`.pptx`/`.potx`) is decomposed into layouts/placeholders/theme; in **default mode** it supplies layout and logo only, with the palette/fonts from 072 tokens; in **firm-brand mode** its theme is extracted into a shared token file used by both 072 and 073.
- **Bespoke vertical templates** (catalyst calendar, position sizing, options payoff, peer book, research deck) are registered, versioned, owned and token/gate-conformant; they change layout/skeleton, not the token palette or the gates.
- A template that is unregistered or token-inconsistent is refused; the house default is not silently substituted without recording the substitution.

## 5. Deck spec and bindings

The builder consumes `deck-spec.schema.json` v2.2 (072 slide plan + model bindings + layouts + charts/tables + source footers + notes + pitch `archetype`/`content_blocks`/`slide_budget`; v2.0/v2.1 decks remain readable). Every content slide has at least one `binding_refs` entry and a `trace_refs` entry for its figures; every binding is `named_range`/`cell`/`citation`. A `named_range` binding declares `name` and must resolve in the supplied model; a declared `expected_value` must equal the model value. The same trace is written into the slide's native speaker notes, and the separate trace report names the model file/sheet/cell/named range or the `/v/` citation. A content slide with no binding or no trace is an orphan and fails.

## 6. Comments and review

- Comments/annotations are read from the OOXML comment parts (`ppt/comments/comment*.xml`, slide rels) with lxml; python-pptx does not expose them.
- Shape-level markups (highlighted text, callout shapes, arrows, freeform annotations) are detected from the slide shape tree, located by slide/shape/nearest object, and surfaced as confirmation items. They are never auto-interpreted as an edit.
- Each native comment maps to a slide/shape and is actionable; the revision reports comment → change → result. An unresolvable comment or markup is surfaced, not guessed.
- A revision is applied to a copy; the source is never overwritten without authorization.

## 7. Structural validation and fidelity

- Run the official-style structural validator (schema, relationships, content types, charts, slide XML) and the LibreOffice open/render. **Zero repair prompts in PowerPoint** is required; a repair prompt is a hard failure.
- Render every slide to an image and inspect it: overflow, overlap, contrast, missing footer, title fit, table auto-paging, footnote collision.
- The pilot target is a median slide similarity ≥0.95 against PowerPoint's own render on the declared fixture set, with zero gross layout defects; font/renderer differences are declared. LibreOffice is the CI renderer; PowerPoint is the acceptance viewer.
- All named deck-QC gates — `structure`, `manifest`, `deck-argument`, `number-consistency`, `design-conformance`, `visual-render`, `traceability`, `source`, `language`, `date`, `narrative`, `contrast`, `typography` and `date-format` — are blocking: any `fail` makes `check_deck` return `ok=false`, and the deck must not be delivered.

## 8. Refresh/roll-forward and sync

- Refresh scans text runs, table cells, chart data, data labels, axis labels, footnotes, source lines and speaker notes for every scale/precision variant of a mapped number. It presents the change list before editing, applies atomically after approval, recalculates or flags derived metrics, preserves formatting and records the applied change set.
- Model→deck sync uses the bindings; a model hash change produces the affected change list, requires approval, applies atomically and records the model hash + change set. A deck with an older model hash is stale and not delivered as current.
- A refreshed or synced deck must pass the §7 QC gates it can affect before it is written; a failed blocking gate aborts the edit and leaves the source deck untouched. A pre-existing `deck-argument` finding is recorded as a warning, and the finished deck still requires a `check-pptx` pass before delivery.

## 9. Design conformance

For every slide:
- every run's font, size and colour resolves to a token (after 4/3);
- every shape fill/line resolves to a token;
- the required zones for the kind are present and in the 072 order (nav band → title → takeaway → exhibit → source → footer);
- the cover, executive summary, divider, appendix and disclaimer match 072's anatomy;
- a normalized side-by-side against 072's deck passes;
- no default PowerPoint or Excel palette leaks into a chart, table or run.

A token/scale/font-substitution change is a design-token version change and invalidates decks built on the previous version.
