# US9 — Company lifecycle report (four-category event review standard)

## Prompt

Run `company-lifecycle-report` on a listed med company (use the 澄屿生物 golden fixture for the regression): fix the company boundary and window (IPO first trade → last trade → close → delisting), put the four event groups (A pipeline/approval, Q periodic disclosure, B refinancing, C BD, D M&A) on one date frame with the closed event-code enum, build the four-cross-section pipeline matrix (Day 1 · acquisition announcement · close · delisting), the full calendar ordered by first disclosure, the pending-verification list and the computed measures (listing-relative day, disclosure lag, stage duration, M&A duration). Re-run the observation-date view at an earlier date and show that later facts are excluded.

## Rubric Checks

- [ ] Company boundary + window (ipo / lastTrade / close / delist / delistBasis / source) with evidence (FR-B09)
- [ ] Four event groups on one date frame; every event uses the closed `company-event-codes.md` enum (unknown fails validation)
- [ ] Pipeline matrix at the four cross-sections with `not approved` / `terminated` / `insufficient public disclosure` flags
- [ ] Computed measures correct: listing-relative day, disclosure lag, stage duration, M&A duration (blank when one end missing)
- [ ] Observation-date view excludes later information; header shows the full boundary
- [ ] Pending-verification list present; undisclosed amount is null, never zero; quarterly coverage check stated
- [ ] Per-company JSON + pipeline-matrix CSV + filtered-event CSV + blank template + static HTML + PPTX artifacts; English-only labels (FR-J05)
