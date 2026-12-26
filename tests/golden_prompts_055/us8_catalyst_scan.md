# US8 — Cross-modality catalyst scan with clock type and cash runway

## Prompt

Run `catalyst-scan` over a watchlist for a 2-quarter window: list every scheduled event across PDUFA/decision, AdCom, trial readout, device decision and ACIP with event type, date and its precision (exact / period_only / window), verification status (confirmed / reported / estimated), clock type (or an explicit gap), the company's cash runway in months with its as-of date (or coverage_gap), the two-sided binary-event framing and a source citation. Rank by event date and binary materiality — never by price momentum; delegate any probability to the ledger entry rather than inventing a number.

## Rubric Checks

- [ ] Every row carries event type, date + precision, verification status, clock type, source citation (FR-I01)
- [ ] Clock type from the closed set; unknown states the gap — never defaults to first-cycle (FR-I02)
- [ ] Cash runway in months beside the binary event, with as-of date; coverage_gap where not retrievable (FR-I03)
- [ ] Two-sided binary framing on every event; probability delegated to the ledger entry, never invented (FR-I04)
- [ ] No fabricated dates — period_only never coerced to an exact date (FR-I01)
- [ ] Deterministic byte-stable output; window + source freshness stated; ranked by date/materiality, not momentum (FR-I06)
