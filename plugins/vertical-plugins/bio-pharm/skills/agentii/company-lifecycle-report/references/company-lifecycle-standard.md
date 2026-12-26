# company-lifecycle-report — Company Lifecycle Standard

Working summary of the four-category company event review standard (spec 055 FR-B09). All text is
an original paraphrase; the canonical fixture is the 澄屿生物 simulated case (187 events, 3
programs, window 2019-01-10 → 2026-09-25).

## 1. Company boundary and window

- Fix the entity by legal name, CIK, historical ticker and exchange; record renames and ticker
  changes. Day 1 = the operating company's first IPO trading day; a reverse merger / de-SPAC takes
  the first trading day under that operating identity after the transaction; the shell's history
  and the related financing are recorded separately.
- Keep distinct: acquisition-agreement signing, first formal public announcement, last trade,
  halt, closing, Form 25 filing, delisting effective. Cross-check against exchange notices, the
  merger completion documents and SEC EDGAR; distinguish delisting from deregistration of
  registration.
- Independent operation ends at control closing; after closing the delisting procedure remains
  until delisting, and the acquirer's later development is a new record. Pre-IPO research history
  is kept with its original dates as Day 1 background.
- `window`: `ipo`, `lastTrade`, `close`, `delist`, `delistBasis`, `source`. A boundary not yet
  confirmed stays pending verification — never backfilled from the closing date.

## 2. Four event groups on one date frame

| Group | Meaning | Examples |
|---|---|---|
| A | pipeline R&D / approval + listing baseline | IPO, DISC, IND, IND_OK, SUB, RECEIPT, ACCEPT, ADCOM, APPROVAL, CRL, RESUB, GOAL_CHANGE |
| Q | periodic disclosure | EARNINGS, FILING |
| B | refinancing | ANN, PRICE, CLOSE, SHOE, ATM |
| C | BD | LICENSE, CO_DEV, EARN, CASH |
| D | M&A | MA_ANN, MA_VOTE, MA_CANCEL, MA_CLOSE, LAST, SUSPEND, FORM25, DELIST |

The full closed enum and the stage vocabulary (`4.1`–`6.12` DD numbering, transaction labels,
`YYYY Qn`, `baseline`) are in `contracts/company-event-codes.md`; an unknown value fails validation.

**Event fields**: `id`, `group`, `project`, `stage`, `code`, `label`, `phase`, `actual`,
`actualText`, `announcement`, `timeET`, `target`, `round`, `deal`, `netM`, `cashM`, `note`,
`source`. One event = one fact; a multi-fact announcement splits into rows sharing the
announcement link; a transaction shares `deal`; amounts are USD millions at the disclosure-date
rate (original currency / rate / date in `note`); unknown = null, ranges kept as text.
`actualText` holds a partial-precision date (month or quarter) when `actual` is blank; `timeET` is
HH:MM US Eastern; `round` is 0 = n/a, 1 = first review cycle, 2 = resubmission cycle.

## 3. Computed measures (natural days, blank when one end is missing)

- **listing-relative day** = date − first trade day + 1
- **disclosure lag** = announcement − actual
- **stage duration** = difference of two confirmed `actual` dates on the same project
- **M&A duration** = close − first formal announcement of the same deal

## 4. Deliverables

- **Company profile** — boundary + key dates + evidence.
- **Pipeline matrix** — four cross-sections (Day 1 · acquisition announcement · close ·
  delisting) with each FDA decision and `not approved` / `terminated` / `insufficient public
  disclosure` flags.
- **Full calendar** — ordered by first disclosure (`announcement`) across the four groups, with
  the quarterly coverage check.
- **Pending-verification list** — missing date, source conflict, undisclosed amount, verification
  scope. Undisclosed is never zero.
- **Per-company JSON** — `window` / `programs` / `events` + identity block (`company`, `ticker`,
  `cik`, `listingType`, `exchange`); one JSON per subject, importable / exportable.
- **Export set** — pipeline-matrix CSV, filtered-event CSV, blank template; all listed in the 072
  manifest with hashes alongside the PPTX.
- **Static interactive HTML** — self-contained, rendered from the same JSON: observation-date
  control, group filters, event detail table, exports; no backend.
- **PPTX** — the primary output, via the 073 shared builder under the 072 report contract
  (`company_lifecycle` report type, episodic cadence).

## 5. Observation-date view

The report takes an observation date; views show only facts disclosed by that date
(`announcement`). An earlier observation excludes later information; the header shows the full
boundary for orientation. Default = the report `as_of` (latest, full timeline); any date between
Day 1 and delisting is accepted.

## 6. Data sourcing and the CT-only private mode

- No persistent company-event table: the skill reads raw `src_documents` (8-K `secondary_labels`,
  10-K/424B4/S-1, transcripts) and derives the event fields per report; missing evidence emits
  `coverage_gap`.
- Stage bands are derived at report time from `clinical_trials_history` (earliest `first_posted` /
  `start_date` per phase sets the band start; the next phase start or
  `fda_approval_event.decision_date` sets the end; current stage = latest phase / approved).
- IND-effective-to-approval days: the IND effective date is derived at report time from
  `src_documents` (IND-cleared / effective disclosures); not found = `—` + `coverage_gap`; the
  approval date is `fda_approval_event.decision_date`.
- Private-company CT-only mode: entity key = sponsor / company name (no ticker); per-pipeline
  table + stage bands + approvals via `fda_approval_event.company_id`; SEC-derived sections emit
  `coverage_gap`; matrix uses a single as-of cross-section.
- Coverage scope: `gold.milestone_universe` (2,159 tickers) ∪ historical acquired/delisted list;
  out-of-scope → explicit `coverage_gap`.
- Quarterly coverage: a fiscal quarter is covered when at least one filing (10-Q/10-K/6-K/20-F)
  or earnings transcript for the quarter exists in `src_documents`; otherwise an uncovered period
  in the pending-verification list.
- Verified JSON input: a filled per-company JSON overrides derived rows with the same natural key
  (`group`, `code`, `project`, `actual` date); verified-only rows are added; the report marks
  which rows came from the verified input.
- Required surfaces: `src_documents`, `clinical_trials_history`, `fda_approval_event`,
  `fda_calendar_event` (+ verified JSON when supplied) — any unavailable → fail closed (072
  FR-005); everything else absent → section-level `coverage_gap`.
