# Event takeaways — authoring playbook

**Type**: `takeaways` · **Badge**: TAKEAWAYS · **Cadence**: event-driven

## What this report is

A post-event debrief — conference, KOL call, site visit, bus tour, expert call.
The reader wants the handful of things that changed their view, company by
company, and what to do about it.

## Method

1. State the event, date and participants on page 1.
2. Write 3–5 Key Takeaways: each is a change in the evidence, not a summary of
   the agenda.
3. Organise by company or theme, one claim heading per section. Each section:
   what was said, what it changes, and the per-stock verdict where the data
   supports one.
4. Add cross-reads: comparisons across companies or against prior expectations.
5. Add the estimate/valuation implication and the **What's Changed** block
   (ticker → field → from → to) where applicable.
6. Keep the source trail: transcript, filing, or channel-check note.

## Data sources

- The event transcript / channel-check record (required).
- `artifacts/{TICKER}/*.md` — the per-company analysis.
- Filings for the baseline facts and the estimate bridge — full view-page URLs
  copied verbatim from the pack (`agentii.ai/v/{owner}/{citation_id}/{page}`)
  across every registered class.

## Failure modes to avoid

- A company section headed by the company name alone; the heading must state
  the takeaway.
- A debrief that repeats the agenda instead of the view change.
- A What's Changed block with no from/to values.
- A per-stock verdict with no evidence behind it.

## Delivery checklist

- Event, date and participants on page 1.
- 3–5 Key Takeaways, each anchored.
- One claim heading per company/theme.
- What's Changed where applicable.
- Assemble and render pass; pages visually reviewed.
