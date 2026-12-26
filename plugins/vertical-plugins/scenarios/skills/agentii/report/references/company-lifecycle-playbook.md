# Company lifecycle report — authoring playbook

**Type**: `company_lifecycle` · **Badge**: COMPANY LIFECYCLE · **Cadence**: episodic

## What this report is

A single-company, full-lifecycle review — IPO first trade → delisting — with the
four-category event calendar on one date frame (spec 055 FR-B09, owner standard
2026-12-26). One report per issuer; primary output is the editable PPTX, with the
per-company JSON, CSVs, blank template and static HTML alongside.

## The four-chapter skeleton (standard's deliverable order)

1. **Company boundary & window** — identity block (`company`, `ticker`, `cik`,
   `listingType`, `exchange`), `window` (`ipo` · `lastTrade` · `close` · `delist` ·
   `delistBasis` · `source`), key dates with evidence.
2. **Pipeline matrix** — four cross-sections: Day 1 · acquisition announcement ·
   close · delisting; each FDA decision and `not approved` / `terminated` /
   `insufficient public disclosure` flags.
3. **Four-category event calendar** — A (pipeline R&D/approval), Q (`EARNINGS` /
   `FILING`), B (refinancing), C (BD), D (M&A) ordered by first disclosure
   (`announcement`), using the closed `company-event-codes.md` enum.
4. **Pending-verification list** — missing date, source conflict, undisclosed
   amount, verification scope; undisclosed is never zero.
5. **Computed measures** — listing-relative day, disclosure lag, stage duration,
   M&A duration (natural days; blank when one end is missing).
6. **Coverage & method** — quarterly coverage check (covered vs uncovered periods),
   observation-date view, coverage_gap notes.

## Event rows

Every event carries: `id`, `group`, `project`, `stage`, `code`, `label`, `phase`,
`actual`, `actualText`, `announcement`, `timeET`, `target`, `round`, `deal`, `netM`,
`cashM`, `note`, `source`. An unknown `group` / `code` / `listingType` fails
validation. One event = one fact; a multi-fact announcement splits into rows sharing
the announcement link; a transaction shares `deal`.

## Observation-date view

Views show only facts disclosed by the observation date (`announcement`); an earlier
observation excludes later information. The header shows the full boundary.

## Required data surfaces (fail closed)

- `src_documents` (filings / transcripts) — at least one pack citation.
- `clinical_trials_history` — at least one NCT record.
- `fda_approval_event` — at least one application / decision.
- `fda_calendar_event` — at least one dated FDA event.
- `company_event_json` — the per-company JSON artifact (`window` / `programs` / `events`).

Any missing → fail closed (072 FR-005); everything else absent → section-level
`coverage_gap`.

## Failure modes to avoid

- An unknown event code (only the closed enum is accepted).
- Backfilling a missing boundary from the closing date.
- Treating an undisclosed amount as zero.
- A calendar that omits the quarterly coverage check.
- Any non-English label (FR-J05) — use `pending verification`,
  `insufficient public disclosure`, `observation date`.

## Delivery checklist

- [ ] Boundary + window populated with evidence
- [ ] Pipeline matrix at the four cross-sections
- [ ] Four-group event calendar with canonical codes
- [ ] Pending-verification list + quarterly coverage check
- [ ] Computed measures (blank where an end is missing)
- [ ] Per-company JSON, CSVs, blank template, static HTML, PPTX (073 builder)
