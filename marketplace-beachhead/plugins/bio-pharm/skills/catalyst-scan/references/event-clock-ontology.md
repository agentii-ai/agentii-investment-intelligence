# catalyst-scan — Event-and-clock ontology

Methodology paraphrase (spec 055 FR-I05). No corpus text is quoted.

## Event types

| Leg | What it is | Date precision |
|---|---|---|
| PDUFA / decision | a dated FDA action goal (NDA/BLA/sBLA) | exact · period_only · window |
| AdCom | a scheduled advisory committee meeting | exact (meeting date) |
| Readout | a trial primary-completion / results window | window or period_only |
| Device decision | 510(k)/PMA/De Novo decision | exact · window |
| ACIP | a CDC ACIP meeting / vote | exact (meeting date) |

## Verification status

- `confirmed` — a source of record (FDA notice, company announcement, registry).
- `reported` — a secondary source reports it.
- `estimated` — derived or implied; never shown as an exact date.

## Clock type (FR-I02)

`first_cycle` · `resubmission_class_a` · `resubmission_class_1` · `extension` · `rtf` ·
`priority_review`.

The clock determines the applicable base rate: a first-cycle review, a Class A/Class 1
resubmission, a 3-month extension and an RTF restart are different denominators. A row whose
clock cannot be determined states the gap; it never defaults to first-cycle.

## CRL taxonomy (FR-I05)

`efficacy` · `CMC-only` · `labeling-only` · `RTF`.

Remedy ladder after a CRL: Type A meeting → formal dispute → Class 1 / Class A resubmission →
a new goal date. A resubmission clock is not a first-cycle clock.

## AdCom signals (FR-I05)

- a **scheduled AdCom** is a risk amplifier (the panel is convened because the case is ambiguous);
- **no AdCom planned** is a de-risking signal only — never a probability;
- an AdCom briefing document that reads critical is a leading negative signal.

## Cash-runway-beside-catalyst convention

Each binary event is shown next to the company's cash runway in months with its as-of date
(`get_company_financials` / `search_xbrl_facts`). Where cash and burn are not retrievable, the
cell carries `coverage_gap` — a runway is never inferred from a sector assumption.

## Two-sided framing

Every binary event names what it decides and the outcome on each side:
approval → launch vs CRL → remedy path; AdCom positive → approval path vs negative → CRL risk.
A probability is never invented here — delegate to `fda-approval-forecast` and cite the ledger
entry.
