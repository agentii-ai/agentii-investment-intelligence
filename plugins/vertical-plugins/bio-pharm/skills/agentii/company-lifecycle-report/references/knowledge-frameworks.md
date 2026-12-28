# company-lifecycle-report — Knowledge Frameworks

Original paraphrase of publicly taught single-company biotech event-review discipline
(spec 055 FR-B09). No external research text is quoted.

## The date-frame discipline

One date frame for every group. Each row stores an **event date** (`actual`, the day the fact
occurred) and an **announcement date** (`announcement`, the earliest verifiable public
disclosure). The observation-date view filters on `announcement` — a fact known only later must
not appear in an earlier view.

## The six dimensions (Biotech Stock Review 1.0)

- **① R&D / approval — A.** One drug × indication × US application (and its original or
  supplemental submissions) per row; each approval is its own row. Clinical milestones (raw `CT_*`
  registry codes included), submission, AdCom, goal dates and decisions are recorded separately;
  the 1.0 vocabulary also carries reference codes (`DATA`, `FDA_HISTORY`, `EXUS`, `ODD`, `SITE`,
  `UPDATE`, …).
- **① filings & call notices — Q.** Periodic filings (10-Q / 10-K / 6-K / 20-F) and earnings-call
  notices / schedules. Quarterly results live in group `E`.
- **② refinancing — B.** PIPE, public offering, registered direct, ATM, convertible — proposed,
  signed, priced, closed, shoe, cancelled; `kind` ∈ `FO` · `PIPE` · `ATM` · `IPO` · `OTHER`. Net
  proceeds only (`netM` single transaction · `periodAmount` period total — exclusive); IPO, unused
  capacity and secondary sales are listed separately.
- **③ BD — C.** Partner, drug, territory, license direction, co-development, upfront, milestones,
  cash received (`CASH` + `periodAmount`), revenue recognition, royalties, termination. Only cash
  received accumulates.
- **④ M&A — D.** Buyer, signing, formal announcement, price changes, vote, regulatory conditions,
  cancel, control closing, delisting procedure. One deal id per transaction.
- **⑤ daily OHLCV — `daily.series`.** US-Eastern trading date, open, high, low, close, volume —
  one row per trading day, strictly ascending; non-trading days and post-delisting dates stay
  empty (never interpolated); record the adjustment basis, splits and cross-source differences.
- **⑥ quarterly earnings — `earnings` / E.** One row per release date (Q4 and full-year released
  the same day count once): `quarter`, `period`, `release`, actual vs consensus (`eps`, `epsEst`,
  `epsMark`; `rev`, `revEst`, `revMark`), `releaseTime` / `session`, the reaction fields and
  `sensitive`. `earningsNotices` (notices / schedules) stay group `Q`.

## Earnings marks

- EPS to $0.01, revenue to $M 3 dp; `delta = actual − estimate`; mark `+` above, `-` below, `*`
  equal, `NA` when either side is missing.
- Negative EPS compares numerically — a smaller loss is a higher EPS.
- `session` derives from `releaseTime`: pre-market (`< 09:30`) reacts the same day, post-market
  (`>= 16:00`) the next trading day, in-session otherwise; an unverified time does not borrow the
  SEC receipt time. `sensitive` marks a revenue mark that flips under the alternative consensus
  estimate.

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
