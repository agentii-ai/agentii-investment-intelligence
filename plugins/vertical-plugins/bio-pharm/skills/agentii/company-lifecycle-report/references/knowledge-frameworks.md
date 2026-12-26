# company-lifecycle-report — Knowledge Frameworks

Original paraphrase of publicly taught single-company biotech event-review discipline
(spec 055 FR-B09). No external research text is quoted.

## The date-frame discipline

One date frame for every group. Each row stores an **event date** (`actual`, the day the fact
occurred) and an **announcement date** (`announcement`, the earliest verifiable public
disclosure). The observation-date view filters on `announcement` — a fact known only later must
not appear in an earlier view.

## The five groups

- **A — pipeline R&D / approval + listing baseline.** One drug × indication × US application (and
  its original or supplemental submissions) per row; each approval is its own row. The DD stage
  numbering runs 4.1–4.8 (IND) · 5.1–5.8 (Phase I–III) · 5.9–6.4 (submission) · 6.5–6.12
  (decision). Clinical milestones, submission, AdCom, goal dates and decisions are recorded
  separately.
- **Q — periodic disclosure.** Earnings releases and periodic filings for each fiscal quarter.
- **B — refinancing.** PIPE, public offering, registered direct, ATM, convertible — proposed,
  signed, priced, closed, shoe, cancelled. Net proceeds only; IPO, unused capacity and
  secondary sales are listed separately.
- **C — BD.** Partner, drug, territory, license direction, co-development, upfront, milestones,
  cash received, revenue recognition, royalties, termination. Only cash received accumulates.
- **D — M&A.** Buyer, signing, formal announcement, price changes, vote, regulatory conditions,
  cancel, control closing, delisting procedure. One deal id per transaction.

## Derived-measure definitions

- listing-relative day — date − first trade day + 1
- disclosure lag — announcement − actual
- stage duration — two confirmed `actual` dates on the same project
- M&A duration — close − first formal announcement

Natural days; when one end is missing the measure is blank, not estimated.

## Pending-verification discipline

A missing date, a source conflict, an undisclosed amount and an unverified scope each go on the
pending-verification list. Undisclosed is never zero; a missing boundary is never backfilled from
a neighbouring date. The quarterly coverage check names uncovered periods explicitly instead of
reporting "no events".

## Badge discipline

- `[FACT]` — sourced event rows and their dates.
- `[DEDUCTED]` — computed measures (listing-relative day, lag, durations, shares).
- `[VIEW]` — the review's positioning judgments; never conflated with facts.
