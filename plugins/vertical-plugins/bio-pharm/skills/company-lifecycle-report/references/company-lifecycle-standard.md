# company-lifecycle-report — Company Lifecycle Standard (Biotech Stock Review 1.0)

Working summary of the six-dimension Biotech Stock Review 1.0 standard. All text is an original paraphrase; the canonical fixture is the frozen CRNX baseline
(2,041 daily · 33 quarters · 452 events · 19 programs · 19 trials; `fixtures/company-lifecycle-six-dim/`).
The four-category 澄屿生物 simulated case (187 events, 3 programs, window 2019-01-10 → 2026-09-25)
remains the legacy validation regression fixture.

## 1. Company boundary and window

- Fix the entity by legal name, CIK, historical ticker and exchange; record renames and ticker
  changes. Day 1 = the operating company's first IPO trading day; reverse-merger / de-SPAC takes the
  first trading day under that operating identity after the transaction.
- Keep distinct: acquisition-agreement signing, first formal public announcement, last trade, halt,
  closing, Form 25 filing, delisting effective. Distinguish delisting from deregistration.
- `window`: `ipo`, `maAnnouncement`, `lastTrade`, `close`, `delist`, `delistBasis`, `asOf`, `source`.
  A boundary not yet confirmed stays pending verification — never backfilled from the closing date.
- Private (CT-only) companies: entity key = sponsor / company name (no ticker).

## 2. The six dimensions on one date frame

| Dimension | Data | Notes |
|---|---|---|
| ① R&D / approval | `programs` · `trials` · group `A` | drug × indication × application; IND, CT registry (`CT_*` included), enrollment, primary completion, readout, submission, PDUFA, AdCom, CRL, resubmission, approval |
| ① filings & call notices | group `Q` | 10-Q / 10-K / 6-K / 20-F (`FILING`), earnings-call notices / schedules (`CALL`, `PLAN`, `CANCEL`); quarterly results go to `E` |
| ② refinancing | group `B` | `kind` ∈ `FO` · `PIPE` · `ATM` · `IPO` · `OTHER`; `netM` vs `periodAmount` exclusive |
| ③ BD | group `C` | license, co-development, upfront, milestones, cash received (`CASH` + `periodAmount`) |
| ④ M&A | group `D` | `MA_ANN` → `MA_VOTE` → `MA_CLOSE` → `LAST` → `SUSPEND` → `FORM25` → `DELIST` |
| ⑤ daily OHLCV | `daily` | `series[]` 6 columns `[date, open, high, low, close, volume]`, America/New_York, USD, shares; strictly ascending; no non-trading / post-delisting rows |
| ⑥ quarterly earnings | `earnings` · group `E` | one row per release date, code `EARNINGS`; actual vs consensus (`eps` / `epsEst` / `rev` / `revEst`) + marks, session, reaction, `sensitive`; `earningsNotices` stay in Q |

Code vocabulary: **Biotech Stock Review 1.0** (`contracts/company-event-codes.md`) — groups
`A` · `Q` · `B` · `C` · `D` · `E`; raw `CT_*` registry codes and reference codes (`DATA`,
`FDA_HISTORY`, `CALL`, `PLAN`, `NEGOTIATE`, `REV`, `EXUS`, `ATM_SALE`, `GRANT`, `ODD`, `EQUITY`,
`SITE`, `AMEND`, `CLEAR`, `LITIGATION`, …) are ordinary 1.0 codes.

**Event fields (1.0)**: `id`, `group`, `code`, `label`, `stage`, `project`, `phase`, `round`,
`deal`, `actual`, `actualText`, `announcement`, `target`, `timeET`, `basis`, `note`, `source`,
`source2`; optional `alsoProjects`, `approvalId`, `kind` (B), `periodAmount`, `originalGroup`. One
event = one fact; a multi-fact announcement splits into rows sharing the announcement link; a
transaction shares `deal`; amounts USD millions, unknown = null, ranges kept as text.

**Earnings marks**: EPS to $0.01, revenue to $M 3 dp; `+` above, `-` below, `*` equal, `NA` missing;
a smaller loss is a higher EPS; `session` from `releaseTime` (pre-market same day, post-market next
trading day; never borrow the SEC receipt time); `sensitive` = the revenue mark flips under
`altRevEst`.

## 3. Computed measures (natural days, blank when one end is missing)

- **listing-relative day** = date − first trade day + 1
- **disclosure lag** = announcement − actual
- **stage duration** = difference of two confirmed `actual` dates on the same project
- **M&A duration** = close − first formal announcement of the same deal

## 4. Deliverables

- **Per-company JSON** — the Biotech Stock Review 1.0 data JSON verbatim
  (`contracts/company-lifecycle-data-json.md`): `company` · `ticker` · `window` · `programs` ·
  `events` · `trials` (10-column rows) · `daily` · `earnings` · `earningsNotices` · `earningsBasis` ·
  `highlights` · `memo` · `fundingNote` · `estimatePolicy`. The same JSON is the generator input.
- **1.0 `review.html`** — data JSON → `generate.cjs` → `review.html` (offline; Node built-in modules;
  `assets/biotech-stock-review/`); page CSV exports: daily · earnings · filtered events.
- **PPTX** — the **primary** output, via the 073 shared builder under the 072 report contract
  (`company_lifecycle` report type, episodic cadence).
- **Export set** — pipeline-matrix CSV, filtered-event CSV, blank template
  (`asset: 新公司空白数据.json`), pending-verification list; all listed in the 072 manifest.
- **Company profile / pipeline matrix** — boundary + key dates + evidence; cross-sections Day 1 ·
  acquisition announcement · close · delisting (active-company mode: Day 1 + `as_of`).
- **Pending-verification list** — missing date, source conflict, undisclosed amount, verification
  scope. Undisclosed is never zero.

## 5. Observation-date view

The report takes an observation date; views show only facts disclosed by that date (`announcement`).
The **actual-date** view shows the ex-post reconstruction (facts that were disclosed later). A
target date is never treated as an actual date. Default = the report `as_of` (latest, full timeline);
any date between Day 1 and delisting is accepted.

## 6. Data sourcing and the CT-only private mode

- No persistent company-event table: the skill reads raw `src_documents` (8-K `secondary_labels`,
  10-K/424B4/S-1, transcripts) and derives events per report; missing evidence emits `coverage_gap`.
- Stage bands derive at report time from `clinical_trials_history`; `trials` are 10-column rows.
- Private-company CT-only mode: entity key = sponsor / company name; per-pipeline table + stage
  bands + approvals; SEC-derived sections emit `coverage_gap`.
- Coverage scope: `gold.milestone_universe` (2,159 tickers) ∪ historical acquired/delisted list;
  out-of-scope → explicit `coverage_gap`.
- Quarterly coverage: a fiscal quarter is covered when at least one filing (10-Q/10-K/6-K/20-F) or
  earnings transcript exists in `src_documents`; otherwise an uncovered period.
- Required surfaces: `src_documents`, `clinical_trials_history`, `fda_approval_event`,
  `fda_calendar_event` (+ verified JSON when supplied) — any unavailable → fail closed (072 FR-005);
  everything else absent → section-level `coverage_gap`.

## 7. Validation (1.0)

The Biotech Stock Review 1.0 data JSON is validated by `prepare.js` (normative) and its Python port
`validate_company_json_1_0` (`scripts/company_lifecycle_validate.py`): groups A–E; 1.0 code
vocabulary; OHLCV invariants; earnings date/quarter uniqueness + marks + session derivation +
reaction + `sensitive`; `dates` markers; `highlights` reference an existing announcement; B `kind`
defaulting; `netM` vs `periodAmount` exclusivity; window bounds.

## 8. Review capabilities

The five-company validation report is the reference for these six-dimension
`review.html` capabilities:

- **Quarterly earnings disclosure block** — per-quarter EPS / revenue actual vs consensus
  (`pipeline.earnings_calendar` via `search_earnings_calendar`; `eps` / `epsEst` / `rev` / `revEst`),
  quarter coverage check (`covered / expected`) + missing-quarter flags, transcript count,
  `Export earnings CSV`, and the earnings surprise chart (diverging EPS Δ / revenue Δ bars per
  quarter).
- **Clinical trial inventory table** — NCT · acronym · title · phase · status · enrollment ·
  first posted / start / primary completion / completion · results · why stopped · version count ·
  drugs · conditions; clicking an NCT filters the events table to that trial.
- **Chart series selector** — All / A / E · Quarterly earnings / Q · Filings & calendar / B / C / D
  (+ prev/next) focusing the timeline, density and events table.
- **Filters** — program filter (`All programs / P{n} · drug — indication`), pending-linked filter
  (events named by a pending-verification item), group chip counts, reset filters.
- **Selected-event detail card** — full event fields + evidence quote/locator + view links;
  Previous/Next steps through the currently visible events.
- **Hero stats line and key-date cards** — window · events · trials · programs · pending; eight
  tone-coloured key dates (IPO / Day 1 · NDA/BLA submission · first FDA approval · acquisition
  announced · last trade · merger close · delisting · observation cut-off).

The updated earnings table also carries three platform-only fields adopted as optional
`earnings[]` item fields (`contracts/company-lifecycle-data-json.md`): `analystCount`
(`number_analysts`), `earningsTime` (`earnings_time`), `calendarStatus` (`event_status`) —
`search_earnings_calendar` serves `event_status` today; `number_analysts` / `earnings_time` remain
pending platform support (null until then).

## 9. Drug-knowledge cards (agentii.ai view)

The 1.0 `review.html` links every pipeline program to its agentii.ai view drug-knowledge card
(2026-12-30 Round 2; FR-B09):

- **URL form** — `https://agentii.ai/v/{CHEMBL}/med1/page1` (spec 041 `medical-viewer.md` route; the
  072 `drug_knowledge_card` view-page class). Owner = the ChEMBL id family, `citation_id` = `med1`,
  single page `page1`.
- **Data field** — optional `programs[].drugCard` in the 1.0 data JSON (the verbatim URL;
  `contracts/company-lifecycle-data-json.md`); `prepare.js` / `validate_company_json_1_0` require the
  URL form `https://agentii.ai/v/CHEMBL<digits>/med1/page1` when present — absent/blank when the drug
  matches no `pipeline.drug_knowledge` row (`coverage_gap`).
- **Resolution** — `search_drug_knowledge` / `get_drug_knowledge` (FR-D01): strip the parenthetical
  alias from the program's `drug` (`Paltusotine (PALSONIFY)` → `PALTUSOTINE`; synonyms may be
  empty), take the returned `chEMBL_id`, set `drugCard` =
  `https://agentii.ai/v/{chEMBL_id}/med1/page1`. A typed tool `coverage_gap` (deployed: no 054
  silver `silver/drugs` release) → no link + stated gap; never a fabricated card or ChEMBL id.
- **Render** — `review.html`: a `card ↗` link beside the drug name in the pipeline-comparison
  (`关键时点的管线对照`) matrix row, plus a "Drug cards" list block under the matrix (ChEMBL id ·
  drug name · linked path count). `review.html` only — the PPTX primary, the 072 report body and the
  CSV exports are unchanged.
