# Contract — `company_lifecycle` per-company data JSON (Biotech Stock Review 1.0, FR-B09)

The per-company JSON of `company-lifecycle-report` **is** the Biotech Stock Review 1.0 data JSON,
adopted verbatim (Round 5, 2026-12-28). The same JSON is the generator input:
`data JSON → generate.cjs → review.html` (offline, Node built-in modules only). The schema below is
the `使用说明.md` input-field contract plus the generator-derived fields; `工具/prepare.js` is the
normative validation/normalisation implementation (the Python port is
`scripts/company_lifecycle_validate.py` → `validate_company_json_1_0`).

## Top level

| Field | Type | Notes |
|---|---|---|
| `version` | string, optional | `"Biotech Stock Review 1.0"`; set by the generator when absent |
| `ticker` · `company` | string | required; `ticker` upper-cased by the generator |
| `cik` · `exchange` · `listingType` | string | identity block; `listingType` enum in `contracts/company-event-codes.md` |
| `window` | object | see below |
| `programs[]` | array | `{id, drug, indication, modality, route, application, short, drugCard?, chembl?}` — `modality` may be blank + `coverage_gap`; `short` defaults to `drug · indication`; optional `drugCard` = the verbatim agentii.ai view drug-knowledge card URL `https://agentii.ai/v/CHEMBL<id>/med1/page1` (072 `drug_knowledge_card` view-page class) for the program's drug — absent/blank when the drug matches no `pipeline.drug_knowledge` row (`coverage_gap`); optional `chembl` = the ChEMBL id (`CHEMBL<digits>`) of the drug — MUST equal the id in the `drugCard` URL when both are present; the generator renders a `药物卡 ↗` link beside the drug name in the pipeline-matrix row and in the clinical-trial inventory row (first column), and a "Drug cards" list block under the matrix |
| `trials[]` | array of 10-column rows | positional: `[project id, trial name, registry id, first posted, start, primary completion, study end, results posted, last version in window, note]` |
| `events[]` | array | see `contracts/company-event-codes.md` (group `A` · `Q` · `B` · `C` · `D` · `E`; 1.0 code vocabulary) |
| `daily` | object | see below (⑤ daily OHLCV) |
| `earnings[]` | array | quarterly actual vs consensus (⑥; group `E`) |
| `earningsNotices[]` | array of 4-tuples | `[date, title, note, url]` — earnings-call notices / schedules (stays in group `Q`) |
| `earningsBasis` | object | `{EPS, Revenue, missing, flags}` — consensus source/basis note; `flags` = `{"+", "-", "*"}` labels |
| `highlights[]` | array of 4-tuples | `[announcement date, short title, period note, group]` — must reference an existing announcement |
| `memo` · `fundingNote` · `estimatePolicy` | string, optional | per-case summary · funding basis · estimate source note |

## `window`

`ipo` (first trade day, all listing types share it) is required; `delist` or `asOf` sets the end
(`end = delist || asOf`, derived). Optional `maAnnouncement` (M&A announcement), `lastTrade`, `close`
(closing), `delist`, `delistBasis`, `source` (URL). The generator fills `maAnnouncement` from the
`MA_ANN` event announcement and `close` from the `MA_CLOSE` actual when blank; `close` must not
precede `maAnnouncement`. `delistBasis` notes a derived delisting date (`推算`).

## `events[]`

`id` · `group` · `code` · `label` · `stage` · `project` · `phase` · `round` · `deal` · `actual` ·
`actualText` · `announcement` · `target` · `timeET` · `basis` · `note` · `source` · `source2`;
optional `alsoProjects` · `approvalId` · B `kind` · `periodAmount` · `originalGroup`. One event = one
fact; a multi-fact announcement splits into rows; a transaction shares `deal`. An event must carry
`actual` or `announcement` or `actualText`. `project` and `alsoProjects` reference `programs[].id`.

## `daily` (⑤ daily OHLCV)

| Field | Value |
|---|---|
| `zone` | `America/New_York` (US Eastern trading date) |
| `currency` | `USD` |
| `unit` | `shares` |
| `fields` | `["date", "open", "high", "low", "close", "volume"]` |
| `series[]` | one row per trading date, 6 columns `[date, open, high, low, close, volume]`, strictly ascending, one row per date; no rows for non-trading / post-delisting dates |
| `references[]` | `[id, name, url(, sha256)]` source references |
| `symbol` · `source` · `note` | optional descriptors |

OHLCV invariants: `l > 0`, `h ≥ max(o, c)`, `l ≤ min(o, c)`, integer `volume > 0`, dates within
`[ipo, lastTrade || end]`, ascending.

## `earnings[]` (⑥ quarterly earnings)

`quarter` (`YYYY Qn`) · `period` (period end) · `release` (release date) — required and unique per
release date and per quarter; optional `releaseTime` (`HH:MM`), `session` (`盘前` / `盘中` / `盘后`),
`timingSource`, `secTime`, `form`, `filing`, `filingTime`, `statement`, `sec8k`, `secForm`, `eps`,
`epsEst`, `epsDelta`, `epsMark`, `epsSource`, `rev`, `revEst`, `revDelta`, `revMark`, `revProvider`,
`revSource`, `altRevEst`, `altRevSource`, `sensitive`, `comment`, `summary`, `schedule`,
`scheduleSource`, `call`, `callSource`, `analystCount`, `earningsTime`, `calendarStatus`.

Platform fields (2026-12-29): `analystCount` (`number_analysts`), `earningsTime` (`earnings_time`) and
`calendarStatus` (`event_status`) are optional fields sourced from platform `pipeline.earnings_calendar`
(null / blank when absent); the actual-vs-consensus source for the ⑥ block is `pipeline.earnings_calendar`
(loaded: 137,932 rows · 2,159 tickers — eps_actual 129,040 · eps_estimated 95,807 · revenue_actual 111,945 ·
revenue_estimated 81,038).

Comparison rule: EPS to $0.01, revenue to $M 3 dp; `delta = round(actual, p) − round(estimate, p)`;
`mark` = `+` (actual above), `-` (below), `*` (equal), `NA` when either side is null; negative EPS is
compared numerically (a smaller loss is a higher EPS). `session` is derived from `releaseTime` when
blank: `< 09:30` → pre-market, `>= 16:00` → post-market, else in-session. Reaction fields (derived
by the generator): `close`, `change`, `volume`, `nextDate`, `nextClose`, `nextReturn`, `nextVolume`,
`reactionDate`, `reactionReturn`; pre-market uses the release day, post-market the next trading day;
an unverified time does not borrow the SEC receipt time. `sensitive` = the revenue mark changes when
`altRevEst` is used (`revDelta` sign ≠ `revDelta` against `altRevEst`).

Every `E`-group event corresponds to an earnings record (one row per release date, code `EARNINGS`);
when absent the generator creates it from the earnings row with `id = earnings.id` (default
`E-<release>`), `stage = quarter`, `label = "<quarter> 业绩发布 · EPS <mark|NA> · 营收 <mark|NA>"`.
A `E`-group event without a matching earnings record fails validation.

## Derived (generator-computed, not input)

- `earnings` marks / deltas / session / reaction fields / `sensitive` (above);
- `events[].kind` defaulting for group `B` (see `contracts/company-event-codes.md`);
- `window.end` · `window.maAnnouncement` · `window.close` fallback from the event table;
- `dates[]` — derived date markers (first trade, submission announcement, FDA approval, M&A
  announcement, last trade, closing, delisting, as-of), sorted ascending;
- `highlights[]` — filtered to the window and to dates with a later trading day;
- `events[]` — sorted by `announcement || actual`, `earnings[]` sorted by `release`.

## Validation

`validate_company_json_1_0(doc)` (the Python port of `prepare.js`) returns the list of problems:
groups `A`–`E`; a present `programs[].drugCard` must be a well-formed drug-knowledge-card view URL (`https://agentii.ai/v/CHEMBL<digits>/med1/page1`) and a present `programs[].chembl` must match `CHEMBL<digits>` and equal the id in `drugCard` when both are present; 1.0 code vocabulary; OHLCV invariants; earnings date/quarter uniqueness and mark
rules; session / reaction / `sensitive`; `highlights` reference an existing announcement; B `kind`
defaulting; `netM` / `periodAmount` exclusivity; window bounds. `prepare.js` remains the normative
implementation and the generator runs it on every `generate.cjs` invocation.
