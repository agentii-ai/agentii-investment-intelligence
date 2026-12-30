# Contract — Landscape deck HTML (072)

**Status**: normative · **Spec**: FR-070–FR-087, FR-090–FR-095 · **Template**: `plugins/vertical-plugins/scenarios/templates/deck-report.html`

The author writes `deck/body.html` against `deck/slide-plan.yaml`; the assembler injects the title slide, navigation band, disclaimer and speaker-notes reference. The deck is a **print/present PDF**, not a browser app and not PPTX.

## 1. Slide geometry

- One `<section class="slide" data-slide="N">` per PDF page; no nested slides.
- **16:9 at 720 × 405 pt (10 × 5.625 in)**. `@page { size: 10in 5.625in; margin: 0 }`; every slide is exactly that box.
- Slide numbering is contiguous `1..N`; the assembler renumbers and refuses a gap.
- Each slide is one of: `cover`, `executive_summary`, `divider`, `content`, `appendix`, `disclaimer`.

## 2. Slide grammar

| Slide kind | Required content | Exemptions |
|---|---|---|
| `cover` | Title, one-line subtitle (governing thought/scope), type badge, date, primary ticker identity (logo/wordmark + ticker list), publisher contact `publisher@agentii.ai`, one-line compliance notice | No exhibit, no nav band |
| `executive_summary` | Governing thought + 3–4 pillars, each traceable to a section | May be text/tiles; no exhibit required |
| `divider` | Section conclusion (one sentence), section number/name | No exhibit |
| `content` | One-sentence action title, one exhibit, source line, optional 1–2 line takeaway | Must have an exhibit |
| `appendix` | Supporting material, definitions, method notes; the assembler-owned **sources appendix slide** (`view-page-citations.md`; not emitted when the body cites no view-page link) sits immediately before the disclaimer slide and is not a content section | No exhibit required |
| `disclaimer` | Full legal disclaimer | No exhibit; final slide |

## 3. Content slide structure

```html
<section class="slide" data-slide="8" data-section="margin-durability">
  <header class="slide-head">
    <span class="deck-title">Value Chain Profit Pool Map</span>
    <span class="section-indicator">Motion and sensing</span>
    <span class="slide-number">08</span>
  </header>
  <h2 class="slide-title">Actuation is 51–88% of humanoid BOM, straddling the falsifier</h2>
  <p class="slide-takeaway">The share is untestable from public filings, so the leg stays indeterminate.</p>
  <figure class="slide-exhibit" data-exhibit data-exhibit-ref="Exhibit 8">
    <img src="data:image/svg+xml;base64,…" alt="…">
    <figcaption>Source: filed segment data; external teardown. Units: % of BOM.</figcaption>
  </figure>
  <footer class="slide-foot">Source: … · page 8 of 18</footer>
</section>
```

**Rules (`deck-content`):** exactly one message; the title is a one-sentence claim ≤20 words; one exhibit per content slide; the exhibit carries the plan's `exhibit_ref` in `data-exhibit-ref` and a source line carrying the view-page link for its data surface (FR-092, FR-095; `view-page-citations.md`); layout reads title → takeaway → exhibit → source, left-to-right and top-to-bottom; the navigation band names the deck, the current section and the slide number.

## 4. Navigation and footer

Every slide after the cover carries:

- a persistent **navigation band**: deck title, current section, slide number;
- a **source line** on every exhibit;
- a **slide number footer** (`N of M`).

The band is a visual table of contents, not a duplicate of the section divider. The current section is highlighted.

## 5. Deck cover (title slide)

The cover is **template-owned** and filled from `deck/front-matter.json`; the author writes from the executive summary onward. The assembler counts template-owned slides (cover, disclaimer) plus authored slides and refuses a slide-count mismatch. The cover is **not** the portrait report's two-column cover. It is a 16:9 title slide:

- deck title (large), one-line subtitle (governing thought or scope);
- report-type badge (`THESIS`, `TRACKER`, `TAKEAWAYS`, `MARKET SHARE`);
- date and primary ticker identity (logo or wordmark, ticker list);
- one-line compliance notice pointing to the final disclaimer slide;
- no executive summary, no Key Takeaways, no metadata table copied from the report.

## 6. Speaker notes

`deck/speaker-notes.md` is a separate artifact, keyed by slide number. Each entry:

```markdown
## Slide 8 — Actuation is 51–88% of humanoid BOM, straddling the falsifier
Narration: the number is a range from a teardown, not a filing; the falsifier therefore cannot fire.
```

Every content slide has a note; a note with no slide fails; notes never print in the PDF.

## 7. Design tokens and template separation

- Both templates consume `templates/design-tokens.json` (fonts, colours, spacing, type scale) injected as CSS variables at assembly.
- The deck has its own template; adding a variant must not fork either template.
- No external CSS/JS/font/image; all assets base64.

## 8. Gate summary

| Gate | Rule | Blocking? |
|---|---|---|
| `deck-plan` | slide plan present and valid | yes |
| `deck-grammar` | cover/exec summary/dividers/content/appendix/disclaimer in order | yes |
| `deck-title` | one-sentence claim ≤20 words; no label | yes |
| `deck-exhibit` | one exhibit per content slide; source line | yes |
| `deck-nav` | navigation band on every slide after cover | yes |
| `deck-notes` | speaker notes cover every content slide | yes |
| `deck-geometry` | 720 × 405 pt; page count equals slide count; no overflow | yes |
| `deck-budget` | slide count within the type's declared budget | yes |
| `deck-traceability` | every slide traces to a slide-plan message; exec summary traces to sections | yes |
| `deck-disclaimer` | full disclaimer final slide; cover notice present | yes |
| `deck-citations` | exhibit slide source lines carry view-page links; assembler-owned sources appendix slide immediately before the disclaimer slide; anti-fabrication + coverage gates | yes |

## 9. Explicit non-goals

- No PPTX (spec 074), no Excel (spec 073), no interactive web deck.
- No Morgan Stanley content; the 16:9/navigation-band/chart-led patterns are layout references only.
- No rating, price target or analyst certification.
