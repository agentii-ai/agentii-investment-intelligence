# Variant-perception contract (spec 055 FR-F01/F03/F04)

Every med-pharm skill (19 skills, bio-pharm vertical) **closes every analysis output with the
four-block variant-perception contract**. The contract is the closing block of the deliverable and
of the Final Summary (TUI). A skill references this file with a one-line pointer instead of
inlining the prose.

## The four blocks (all required, in order)

```
### Variant Perception
1. Consensus baseline — <what the market / consensus expects> · source · as of <YYYY-MM-DD>
2. Variant view — <the differentiated read> | "no variant view"
3. Delta and driver — <size of the divergence> · <the specific evidence producing it>
4. Falsifier — <the observable that would invalidate the variant view: metric = X, threshold = Y, source = Z>
```

1. **Consensus baseline** — the market / consensus expectation the analysis is measured against,
   with its **source** and **as-of date**. Where no consensus is retrievable, the block states
   **"no consensus retrievable"** explicitly — a fabricated baseline is never permitted (FR-F04).
   Company-level consensus uses the earnings/consensus surface (`search_earnings_calendar`); a
   consensus that cannot be sourced is not inferred from price, momentum or a sector average.
2. **Variant view** — the differentiated read. Where no differentiated view exists the skill
   **states "no variant view" explicitly**; restating consensus as a variant fails the eval gate
   (FR-F04).
3. **Delta and driver** — the **size** of the divergence and the **specific evidence** producing
   it (the driver), cited.
4. **Falsifier** — the observable that would invalidate the variant view (the MS bull/bear pivot
   pattern). It MUST be mechanically checkable: **metric + threshold + source** (FR-H05). A prose
   falsifier is not a falsifier.

## Rules

- **Missing block = fail.** An output missing any of the four blocks fails the golden-prompt eval
  gate (FR-F04). A block filled with consensus restated as a variant fails too.
- **No fabricated consensus baselines.** A baseline is either cited (source + as-of date) or
  declared unretrievable.
- **Badges.** Blocks 1 and 3 are `[FACT]`/`[DEDUCTED]`; block 2 and the falsifier are `[VIEW]` —
  the three badges are never merged.
- **`peer-bench-med` and `sector-overview-med`** use this contract as their **primary framing** —
  the cross-sectional divergence (the have/have-not map) — not a neutral metric table with a
  variant block appended (FR-F03).
- **Hypothesis link.** The falsifier block IS the hypothesis register's `wrong_if` (FR-H05); a
  hypothesis without a mechanically checkable falsifier is not registered.
- **The contract is layered, not replacing** the 067 validation contract (claims block, three-valued
  verdicts, withhold-on-failure, FR-K01). Where the two disagree, the stricter check wins.
