# Thematic deep-dive — authoring playbook

**Type**: `thematic` · **Badge**: THESIS · **Cadence**: episodic

## What this report is

A multi-source investment argument over a defined universe. The reader should be
able to state the call, its two-to-four supporting pillars, the evidence under
each, and what would change the view — from the report alone.

## Method

1. State the governing thought in one sentence (the page-1 lede).
2. Choose 2–4 pillars; each must be falsifiable and point at an investment
   consequence.
3. For each pillar, select the strongest evidence from the pack: a filing fact,
   a segment comparison, a peer analogue, or a model output. Prefer evidence
   that could disprove the pillar.
4. Build 2–5 evidence chapters. One chapter = one question = one conclusion.
5. End with stock implications, what would change the view, and coverage/data
   quality.

## Data sources

- `_cross/*_synthesis.md` — the cross-stock synthesis (required).
- `report/metrics.json` — per-ticker key metrics and conclusions.
- `artifacts/{TICKER}/*.md` — the underlying analysis artifacts.
- The pack's view-page links (`agentii.ai/v/{owner}/{citation_id}/{page}`) are
  the only valid citation form — copied verbatim, across every registered class
  (document citations, drug-knowledge cards `CHEMBL…/med1`, universe snapshots
  `universe/drugsN|devicesN`); the assembler builds the View pages / Sources
  appendix.

## Chapter skeleton

| Chapter | Required | What it must contain |
|---|---|---|
| front_matter | yes | Page-1 lede, 3–5 Key Takeaways with anchors, optional What's Changed |
| story_in_numbers | yes | 4–8 KPI tiles with sources; one exhibit |
| thesis_pillars | yes | Each pillar: claim, verdict, evidence, falsifier result |
| evidence_chapters | 2–5 | One conclusion per chapter; 2–4 evidence-backed pillars |
| stock_implications | yes | What the conclusion means for the position/expectation |
| what_would_change | yes | The falsifiers/catalysts that would move the view |
| coverage_and_method | yes | Coverage gaps, data-quality flags, method in prose |
| disclaimer | template | Injected by the assembler; never authored |

## Exhibit expectations

- At least 3 numbered exhibits across the report.
- Every quantitative chapter has ≥1 exhibit.
- Each exhibit: number, title, takeaway sentence, source, units, period.
- Charts: ≥3 data points, x/y labels, units, source. A 2-point line is not a
  chart; it is a decoration.

## Failure modes to avoid

- A chapter that is only a table plus a caption.
- A heading that is a label (`Overview`, `Analysis`, a ticker) rather than a
  claim.
- Reader-facing process metadata (artifact counts, task counts, retrieval logs,
  `metric=… threshold=…` blocks). Put method notes in the method chapter, in
  prose.
- A summary that states a number the body does not carry.
- Five pillars in one chapter (split it) or one pillar (merge it).

## Delivery checklist

- Type declared in `report/report.json`.
- Outline finalised before the body.
- Body chapters, exhibits and implication complete.
- Every exhibit value is in the pack/metrics; a derived delta or share says
  "Derived from …" in `data-exhibit-source` (FR-042).
- Front matter authored last; every takeaway anchored.
- `assemble` and `render` pass; every rendered page visually reviewed.
