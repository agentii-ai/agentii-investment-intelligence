# Approval forecast — authoring playbook

**Type**: `approval_forecast` · **Badge**: APPROVAL FORECAST · **Cadence**: event-driven

## What this report is

A forward regulatory judgment for one decision — an application (NDA/BLA) or a
`pre_application` drug–indication asset — anchored on the approval base rate, the
six-factor basis and the precedent set (spec 055 FR-G01–G16, FR-J01, 2026-12-27).
One judgment per report: one as-of date, one falsifier, one probability.

## The chapter skeleton

1. **Decision in scope & as-of** — pathway, product, indication, submission class,
   review designation, PDUFA / decision date where known, clock type; the as-of date.
2. **Probability & derivation** — the probability with its as-of date; the anchor
   (`approval_stratum` or `adcom_conditional` with the ambiguity archetype) and the
   six-factor basis (efficacy · safety · label scope · trial design · precedent ·
   AdCom risk) with evidence-or-gap per factor; `no_view` is its own state, never a
   low probability.
3. **Precedent set** — named members with `citation_id`s; ≥5 verified outcomes
   required to anchor (1–4 = `anecdotal_precedent`); the stratum used and any
   widening path.
4. **Falsifier & what-would-change** — the falsifier triple (metric · threshold ·
   source) and the events that would move the view.
5. **Risks / coverage gaps** — field-level gaps, the decision-value readout and the
   four-block variant-perception contract.

## Required data surfaces (fail closed)

- The approval-forecast ledger judgment (`search_approval_forecasts`) — probability,
  anchor and factors.
- The approval base rate (`search_approval_base_rates`) — stratum, n, precedent set.
- The AdCom decision record (`get_adcom_decision`) where an AdCom is scheduled or
  conditional.
- Source-document citations for the evidence behind each factor.

Any missing → fail closed (072 FR-005); everything else absent → section-level
`coverage_gap`.

## Failure modes to avoid

- A probability with no anchor or no as-of date.
- Anchoring on <5 verified outcomes without the `anecdotal_precedent` flag.
- Merging the judgment into the outcome record, or presenting a pending outcome as
  decided.
- A factor without an evidence grade or an explicit gap.

## Delivery checklist

- Decision in scope, as-of date, clock type and falsifier stated on page 1.
- Every exhibit carries takeaway + source + units + period.
- Front matter authored last with the body hash.
