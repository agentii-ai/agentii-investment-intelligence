# Company event code vocabulary — Spec 055 (FR-B09, 2026-12-26)

Closed canonical enum for `events[].group` and `events[].code` in the `company_lifecycle` per-company JSON. Every event row maps to exactly one `group` and one `code`; an unknown value fails validation. Terms are English (FR-J05).

## Group enum

`A` — pipeline development / approval + listing baseline · `Q` — periodic disclosure · `B` — refinancing · `C` — BD · `D` — M&A

## Code enum by group

### A — development / approval + listing baseline

`IPO`, `DISC`, `PREIND`, `IND`, `IND_R`, `IND_OK`, `HOLD`, `READY`, `IRB`, `SITE`, `FPI1`, `FPI2`, `FPI3`, `DOSE`, `POC`, `ENR2`, `ENR3`, `END1`, `END2`, `END3`, `RESULT1`, `RESULT2`, `RESULT3`, `LOCK`, `MID`, `MID3`, `IIb`, `EOP2`, `EOP2DOC`, `SUB`, `RECEIPT`, `ACCEPT`, `ADCOM`, `INSPECT`, `AD_PLAN`, `DAY74`, `LATE`, `REPLY`, `IR_REPLY`, `IR`, `PRE`, `DOSSIER`, `FULL`, `APPROVAL`, `CRL`, `RESUB`, `GOAL_CHANGE`

### Q — periodic disclosure

`EARNINGS`, `FILING`

### B — refinancing

`ANN`, `PRICE`, `CLOSE`, `SHOE`, `ATM`

### C — BD

`LICENSE`, `CO_DEV`, `EARN`, `CASH`

### D — M&A

`MA_ANN`, `MA_VOTE`, `MA_CANCEL`, `MA_CLOSE`, `LAST`, `SUSPEND`, `FORM25`, `DELIST`

## Stage vocabulary

`stage` carries the standard's DD stage numbering for A-group pipeline events — `4.1`–`4.8` (IND), `5.1`–`5.8` (Phase I–III), `5.9`–`6.4` (submission), `6.5`–`6.12` (decision) — the transaction stage label for B/C/D, the fiscal-period label (`YYYY Qn`) for Q, and `baseline` for the listing baseline.

## Identity block

Top-level JSON fields: `company`, `ticker`, `cik`, `listingType`, `exchange`. The CT-only private mode leaves `ticker` / `cik` / `listingType` blank.

### `listingType` enum

`IPO` · `de-SPAC` · `reverse_merger` · `spin_off`

## Event field semantics

- `actualText` — partial-precision text when only a month or quarter is known; `actual` is left blank.
- `timeET` — announcement time in US Eastern (HH:MM), when known.
- `round` — review cycle number: `0` = not applicable (non-review event), `1` = first review cycle, `2` = resubmission cycle.
