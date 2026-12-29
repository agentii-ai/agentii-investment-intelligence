# Contract — Portrait report HTML (072)

**Status**: normative · **Spec**: FR-010–FR-046 · **Template**: `plugins/vertical-plugins/scenarios/templates/thesis-report.html`

The author writes `report/body.html` and `report/front-matter.json`; the assembler injects the cover, chrome and disclaimer. This contract defines what each side may emit and what the gates measure.

## 1. Page model

- One `<section class="page" data-report-page="N">` per printed page; no nested sections.
- US Letter: `@page { size: letter; margin: 0 }`; `.page { width: 215.9mm; height: 279.4mm }`; the content box is 185.9 × 247.4 mm at the template's 16/15 mm padding.
- Page 1 is the cover, owned by the template. Pages 2..N−1 are authored. The final page is the template-owned disclaimer.
- Page numbering is contiguous `1..N`; the assembler renumbers and refuses a gap.

## 2. Cover (page 1)

The template renders two columns and the assembler fills the values from `report/front-matter.json`:

```html
<section class="page cover" data-report-page="1">
  <div class="cover-left">
    <header class="masthead">… agentii brand, tagline, contact publisher@agentii.ai …</header>
    <div class="dateline">2026-11-10 12:00 UTC</div>
    <div class="sector-region">Biopharma | North America</div>
    <h1 class="cover-title">…</h1>
    <p class="cover-lede">… ≤90 words …</p>
    <section class="key-takeaways"><ol><li data-anchor="chapter:margin-durability,exhibit:4">… ≤30 words …</li></ol></section>
    <section class="whats-changed">… optional …</section>
  </div>
  <aside class="cover-right">
    <div class="company-identity">… logo | wordmark, company, ticker/exchange …</div>
    <div class="report-badge">THESIS</div>
    <dl class="cover-meta">… type/version, generated, as-of, tickers+weights, pins, readability …</dl>
    <p class="compliance-notice">… one line …</p>
  </aside>
</section>
```

**Measured constraints (gate `cover-layout`):**

| Constraint | Rule |
|---|---|
| Columns | Two visible columns; left/right content-box width ratio 1.618 ± 0.06 |
| Left zone | Masthead, dateline, `Sector | Region`, title, lede ≤90 words, 3–5 Key Takeaways ≤30 words each, each with a body anchor, and the optional What's Changed block. Anchors are stable ids (`chapter:<id>`, `exhibit:<n>`, `heading:<id>`); the assembler resolves them to final page numbers — a raw page number is never authored |
| Right zone | Logo or wordmark, company/ticker identity, type badge, report/template versions, generated timestamp, as-of, ticker list with weights (top N + "and N more" on overflow; full list on page 2), constitution pin when the thesis declares one, readability score, one-line compliance notice |
| Motif | No decorative pattern, spiral, watermark or ornamental artwork anywhere on page 1 |
| Logo | Base64 data URI, aspect ratio preserved, ≤40 × 20 mm; `wordmark` fallback when no asset |
| Contents | Not on page 1. Reports of 8+ pages carry two-column contents on page 2; shorter reports may omit |
| Offline | No external CSS/JS/font/image; citation hyperlinks permitted |

## 3. Chapter structure (pages 2..N−1)

```html
<section class="page" data-report-page="6" data-chapter="margin-durability">
  <header class="chapter-opener">
    <span class="chapter-number">3</span>
    <h2 data-chapter-heading>Margin durability comes from vertical integration, not from scale</h2>
    <ol class="pillars">
      <li data-pillar="P1"><b>Actuation is internalised across 323 plants.</b> <span class="evidence">sec166/44</span></li>
      <li data-pillar="P2"><b>The margin gap closes as actuation content rises.</b> <span class="evidence">sec166/page77</span></li>
    </ol>
  </header>
  … evidence, exhibits, prose …
  <p class="chapter-implication">The margin premium survives a model-layer price war.</p>
</section>
```

**Chapter grouping.** A chapter is one or more consecutive pages sharing `data-chapter`; the opener (`data-chapter-heading` + pillars) appears **exactly once, on the first page**; later pages carry page-level claim headings and do not repeat the opener.

**Blocking rules (`chapter-pyramid`):** every body page belongs to exactly one chapter; exactly one opener per chapter; the chapter heading is a one-sentence claim, ≤30 words, not a label; 2–4 pillars; every pillar has ≥1 resolvable evidence reference (pack citation pair, exhibit number in the chapter, or heading anchor); no duplicate/near-duplicate chapter heading; an analytical chapter has an implication (a mechanical tracker category may state `no investment implication this period`).

**Process-metadata ban (`reader-facing-prose`):** reader-facing prose must not contain artifact/task/token counts, retrieval logs, run ids, "method note" inventories, or raw `metric=… threshold=…` falsifier blocks. These belong in the method/data-quality chapter, in prose.

## 4. Exhibits

```html
<figure data-exhibit data-exhibit-kind="chart">
  <figcaption>
    <span class="exhibit-number">Exhibit 4</span>
    <span class="exhibit-title">Actuation and sensing are 51–88% of humanoid BOM</span>
    <span class="exhibit-takeaway">The BOM share straddles the 55% falsifier, so the leg is untestable rather than refuted.</span>
  </figcaption>
  <img src="data:image/svg+xml;base64,…" alt="…">
  <div class="exhibit-source">Source: filed segment data; external teardown. Units: % of BOM. Period: FY2024–FY2026.</div>
</figure>
```

**Rules (`exhibit`):** numbering is assigned mechanically in appearance order; title, takeaway, source, units and period are required; the takeaway is a sentence, not a label; a chart has ≥3 data points and axis labels; a quantitative chapter has ≥1 exhibit; `thematic` has ≥3; tables follow `style.md`.

## 5. Running chrome and disclaimer

- Every page after page 1 carries a running head/foot with short title, chapter/type, and `page N of M`.
- The final page is the template-owned `.disclaimer`, sourced from `templates/disclaimer.md`; it is not a chapter and not in the contents.
- The assembler injects reserved classes (`sheet-head`, `sheet-foot`, `reg`, `page-mark`, `cover`, `disclaimer`); the author must not emit them.

## 6. Fragment rules

- `report/body.html` is a fragment: no `<!DOCTYPE>`, `<html>`, `<head>`, `<body>`, `<style>` or `<script>`.
- Allowed tags: `section h1 h2 h3 p ul ol li table thead tbody tr th td b strong i em code a div span br hr blockquote figure figcaption img`.
- `<img>` is allowed only with a `data:` URI; an external image URL fails.
- No id starting `cover-`; no class `cover`, `stale-bar`, `disclaimer`, `sheet-head`, `sheet-foot`, `reg`, `page-mark`.
- Citation links must be copied verbatim from the pack (`…/v/{TICKER}/{citation_id}/{N}`); an unbacked pair fails.

## 7. Measured gates

| Gate | Method | Blocking? |
|---|---|---|
| `cover-layout` | Chrome DOM measurement (`measure_report.py`) | yes |
| `cover-logo` | asset resolution + base64 check | yes |
| `chapter-pyramid` | HTML parse | yes |
| `reader-facing-prose` | prose scan | yes |
| `exhibit` | HTML parse + chart validity | yes |
| `front-matter-traceability` | JSON + body anchors | yes |
| `page-fill` | Chrome DOM last-content bottom; 65–92% | scored (reported) |
| `page-overflow` | real layout engine; estimator is an explicit fallback | yes |
| `readability` | 058 blocking/scored tiers | unchanged |

## 8. Explicit non-goals

- No interactive charts, no external dashboards, no web-native report.
- No rating, price target or analyst certification.
- No Morgan Stanley content; the template shape is the only borrowed element.
