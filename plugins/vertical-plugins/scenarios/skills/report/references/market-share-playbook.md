# Market-share compendium — authoring playbook

**Type**: `market_share` · **Badge**: MARKET SHARE · **Cadence**: recurring

## What this report is

A segment/product share compendium built from the market and peer data the kit
can actually obtain. It is a data product: the reader expects the definition,
the current share, the prior share, and the change.

## Method

1. State the market boundary and the share definition on page 1. "Share" is not
   self-defining: revenue share, unit share and script share are different
   products and must never be mixed in one table.
2. Start with market totals and the trend. One chart, one takeaway.
3. Build share tables by segment or product: current, prior, delta, definition.
4. Track launches/analogues where the data exists; otherwise state the gap.
5. Add segment deep-dives: one claim heading per segment, one exhibit.
6. Close with methodology and definitions: source, period, exclusions, and any
   data-quality caveat.

## Data sources

- Segment/product data and peer financials (required).
- `report/metrics.json` for the series.
- Filing citations for every fact — full view-page URLs copied verbatim from
  the pack (`agentii.ai/v/{owner}/{citation_id}/{page}`); a used universe
  snapshot (`universe/drugsN|devicesN`) or drug-knowledge card
  (`CHEMBL…/med1/pageN`) needs its class link too.

## Failure modes to avoid

- A share table with no stated definition.
- Mixing revenue share and unit share in one column.
- A percentage with no denominator.
- A segment section that restates the table instead of interpreting it.
- A compendium that claims a market size the data does not support.

## Delivery checklist

- Share definition stated on page 1 and on every share table.
- Market totals + trend exhibit.
- Segment/product share tables with current vs prior.
- At least 8 numbered exhibits.
- Methodology and data-quality caveats.
- Assemble and render pass; pages visually reviewed.
