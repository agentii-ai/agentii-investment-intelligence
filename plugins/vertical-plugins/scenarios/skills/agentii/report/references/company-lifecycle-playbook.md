# Company lifecycle report — authoring playbook

**Type**: `company_lifecycle` · **Badge**: COMPANY LIFECYCLE · **Cadence**: episodic

## What this report is

A single-company, full-lifecycle review — IPO first trade → delisting — with the **six-dimension
Biotech Stock Review 1.0** standard on one date frame (spec 055 FR-B09, 2026-12-28 Round 5). One
report per issuer; the **editable PPTX is the primary output**, with the 1.0 `review.html` + data
JSON, the export set (pipeline-matrix CSV, filtered-event CSV, blank template, pending-verification
list) alongside — all listed in the 072 manifest.

## The six dimensions

| Dimension | Data | Notes |
|---|---|---|
| ① R&D / approval | `programs` · `trials` · group `A` | drug × indication × application; raw `CT_*` + reference codes in `events[].code` |
| ① filings & call notices | group `Q` | 10-Q / 10-K / 6-K / 20-F (`FILING`); earnings-call notices / schedules (`CALL`, `PLAN`, `CANCEL`) |
| ② refinancing | group `B` | `kind` ∈ `FO` · `PIPE` · `ATM` · `IPO` · `OTHER`; `netM` vs `periodAmount` exclusive |
| ③ BD | group `C` | license, co-development, upfront, milestones, cash received (`CASH` + `periodAmount`) |
| ④ M&A | group `D` | `MA_ANN` → `MA_VOTE` → `MA_CLOSE` → `LAST` → `SUSPEND` → `FORM25` → `DELIST` |
| ⑤ daily OHLCV | `daily.series` | 6 columns `[date, open, high, low, close, volume]`, America/New_York, USD, shares; strictly ascending; non-trading / post-delisting dates empty |
| ⑥ quarterly earnings | `earnings` · group `E` | one row per release date (code `EARNINGS`); `eps`/`epsEst`/`rev`/`revEst` + marks (`+` `-` `*` `NA`), `session`, reaction, `sensitive`; `earningsNotices` stay in Q |

## The chapter skeleton (standard's deliverable order)

1. **Company boundary & window** — identity block (`company`, `ticker`, `cik`, `listingType`,
   `exchange`), `window` (`ipo` · `maAnnouncement` · `lastTrade` · `close` · `delist` · `delistBasis` ·
   `asOf` · `source`), key dates with evidence.
2. **Pipeline matrix** — Day 1 · acquisition announcement · close · delisting (active-company mode:
   Day 1 + `as_of`); each FDA decision and `not approved` / `terminated` / `insufficient public
   disclosure` flags.
3. **Six-dimension event calendar** — A/Q/B/C/D/E ordered by first disclosure (`announcement`),
   using the 1.0 vocabulary (`contracts/company-event-codes.md`).
4. **Pending-verification list** — missing date, source conflict, undisclosed amount, verification
   scope; undisclosed is never zero.
5. **Computed measures** — listing-relative day, disclosure lag, stage duration, M&A duration
   (natural days; blank when one end is missing).
6. **Coverage & method** — quarterly coverage check (covered vs uncovered periods), observation-date
   view (announcement vs actual date), coverage_gap notes.

## The per-company JSON (the 1.0 data JSON verbatim)

`company` · `ticker` · `window` · `programs` · `events` · `trials` (10-column rows) · `daily` ·
`earnings` · `earningsNotices` · `earningsBasis` · `highlights` · `memo` · `fundingNote` ·
`estimatePolicy` (`contracts/company-lifecycle-data-json.md`). The same JSON is the generator
input: data JSON → `generate.cjs` → `review.html` (offline).

## Event rows

`id` · `group` · `code` · `label` · `stage` · `project` · `phase` · `round` · `deal` · `actual` ·
`actualText` · `announcement` · `target` · `timeET` · `basis` · `note` · `source` · `source2`;
optional `alsoProjects` · `approvalId` · B `kind` · `periodAmount` · `originalGroup`. An unknown
`group` (not A–E) or off-vocabulary `code` fails validation; one event = one fact; a multi-fact
announcement splits into rows; a transaction shares `deal`.

## Earnings marks and the observation-date view

EPS to $0.01, revenue to $M 3 dp; `+` above consensus, `-` below, `*` equal, `NA` missing; a smaller
loss is a higher EPS. `session` from `releaseTime`: pre-market same day, post-market next trading
day; an unverified time never borrows the SEC receipt time. Views show only facts disclosed by the
observation date (`announcement`); the actual-date view is the ex-post reconstruction; a target
date is never an actual date. The header shows the full boundary.

## Required data surfaces (fail closed)

- `src_documents` (filings / transcripts) — at least one pack citation.
- `clinical_trials_history` — at least one NCT record.
- `fda_approval_event` — at least one application / decision.
- `fda_calendar_event` — at least one dated FDA event.
- `company_event_json` — the per-company 1.0 data JSON artifact (`window` / `programs` / `events` /
  `trials` / `daily` / `earnings`).

Any missing → fail closed (072 FR-005); everything else absent → section-level `coverage_gap`
(daily OHLCV and consensus estimates until their FR-K05 surfaces load).

## Failure modes to avoid

- An off-vocabulary event code or a group outside A–E.
- Backfilling a missing boundary from the closing date.
- Treating an undisclosed amount as zero; treating a target date as actual.
- An OHLCV invariant break, a duplicate earnings release date/quarter, or a highlight referencing a
  non-existent announcement (the 1.0 `prepare.js` fails on these).
- A calendar that omits the quarterly coverage check.
- Any non-English report label (FR-J05) — use `pending verification`, `insufficient public
  disclosure`, `observation date`.

## Delivery checklist

- [ ] Boundary + window populated with evidence
- [ ] Six-dimension review (A · Q · B · C · D · E + daily OHLCV) with the 1.0 codes
- [ ] Quarterly earnings rows (marks · session · reaction · sensitive)
- [ ] Pipeline matrix · pending-verification list · quarterly coverage check
- [ ] Computed measures (blank where an end is missing)
- [ ] Per-company 1.0 data JSON, 1.0 `review.html` (via `generate.cjs`), CSV export set, blank
      template, PPTX primary (073 builder, 072 manifest)
