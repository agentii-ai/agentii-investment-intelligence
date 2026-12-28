# catalyst-scan — Knowledge Frameworks

Original paraphrase of publicly taught catalyst-calendar discipline (spec 055 FR-I01–I06).
No external research text is quoted.

## The catalyst calendar as a discovery surface

A catalyst scan answers "what is scheduled, when, with what precision, and what does each event
decide" — it is **not** a probability claim. Where a probability is needed, the scan delegates
to `fda-approval-forecast` and cites the ledger entry.

## Date precision

- **exact** — a dated event (PDUFA date, AdCom meeting date).
- **period_only** — a disclosed period (e.g. a quarter) with no exact day.
- **window** — a readout window (e.g. a primary-completion window).

A period-only event is never shown as an exact date; the precision travels with every row.

## Ranking

Rank by **event date** and **binary materiality** — never by price momentum. The window and
source freshness are stated on every scan. Deterministic: identical inputs give byte-identical
output.

## Cash runway beside the catalyst

The runway clock is the second axis of a binary event: a company that must raise before its
readout is a different risk than one that does not. Runway is stated in months with the as-of
date; where cash / burn are unretrievable → `coverage_gap`.

## Clock types and base rates

The applicable base rate depends on the clock: first-cycle review, resubmission (Class A /
Class 1 / other), 3-month extension, RTF, priority review. A scan that cannot determine the
clock says so.

## Two-sided framing

Every binary event states both outcomes and what each would mean: approval → launch vs CRL →
remedy path; AdCom positive → approval vs negative → CRL risk. The four-block variant-perception
contract closes the scan.

## Badge discipline

- `[FACT]` — sourced calendar rows and their dates.
- `[DEDUCTED]` — runway arithmetic, ranking materiality.
- `[VIEW]` — the scan's framing judgments.

## Pitch-analyst trade-mechanics block (FR-C08, FR-I05, 2026-12-27)

Methodology patterns mined from the BioPharmCatalyst pitch corpus (23 Biotech Bulls episodes + 2
webinars — methodology-only, no content ingested, FR-A02). **Provisional** (corpus-only, below
the ≥5 primary-record floor, FR-A03): the patterns shape framing only and cannot drive a
probability adjustment.

- **Catalyst-date exactness grade** — exact-date catalyst (a dated PDUFA / AdCom / decision) vs
  date-less catalyst (no actionable date).
- **Days-to-catalyst runup window** — the window before the event in which a position is built;
  stated beside the event date, never as a price target.
- **Sell-the-news / trim-and-trail framing** — the event may be fully priced at the date: state
  the two-sided framing (approval → sell-the-news risk; CRL → remedy path).
- **Low-float / cash-above-book screen** — small float and cash above book are context flags for
  an event's move; a line-item screen only, never a ranking key (ranking stays by event date and
  binary materiality).
- **FDA designation premium** — priority review / PRV, breakthrough, orphan designation: a
  designation premium factor in the base-rate stratum reading (FR-G02(5)).
- **CRL-resubmission uplift** — a CRL does not end the asset: the resubmission clock and remedy
  ladder (efficacy · CMC-only · labeling-only · RTF) frame the follow-on catalyst.
- **Conference catalyst windows** — AACR · ASCO · ESMO · ASH · SABCS · JPM dates come from the
  static conference calendar as period-only `window` rows (date precision `window`, verification
  `confirmed`; never abstracts).
