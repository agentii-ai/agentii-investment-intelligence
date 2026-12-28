# Counter-consensus screen — authoring playbook

**Type**: `counter_consensus` · **Badge**: COUNTER CONSENSUS · **Cadence**: episodic

## What this report is

A coverage-universe screen that ranks names by the size of variant perception — the
gap between the market's consensus baseline and the evidence-backed view (spec 055
FR-F01–F04, FR-J01, 2026-12-27). One screen per universe × as-of.

## The chapter skeleton

1. **Screen method & universe** — the universe and as-of date, the consensus
   baseline source, the ranking key (size of divergence), and the coverage gap list.
2. **Ranked variant-perception table** — one row per name: ticker, consensus
   baseline, variant view, delta and driver, falsifier, materiality.
3. **Per-name evidence & falsifier** — the four-block variant-perception contract
   per name (consensus baseline · variant view · delta and driver · falsifier), with
   evidence and the institutional/insider signal block where relevant.
4. **Coverage gaps** — names that could not be ranked and why (`coverage_gap`).

## Required data surfaces (fail closed)

- The ranked variant-perception table (≥1 ranked name) and the consensus baseline
  evidence.
- Source-document citations for the per-name evidence.

Any missing → fail closed (072 FR-005); everything else absent → section-level
`coverage_gap`.

## Failure modes to avoid

- Ranking on momentum, quality or absolute attractiveness instead of divergence.
- A variant view with no consensus baseline (or a declared unretrievable baseline).
- A falsifier that cannot be evaluated (no metric · threshold · source).
- Filler prose in place of the per-name evidence.

## Delivery checklist

- Ranking key and universe stated before the table.
- Every exhibit carries takeaway + source + units + period.
- Front matter authored last with the body hash.
