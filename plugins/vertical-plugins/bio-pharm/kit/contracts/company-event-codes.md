# Company event code vocabulary — Spec 055 (FR-B09, 2026-12-28 — Biotech Stock Review 1.0)

The six-dimension company-lifecycle report (`company_lifecycle`, Biotech Stock Review 1.0, 2026-12-28)
uses the **1.0 code vocabulary** and the group list `A` · `Q` · `B` · `C` · `D` · `E`. `events[].code`
carries the 1.0 token as-is — raw `CT_*` registry codes and reference codes are part of the vocabulary
(the earlier `CT_*` → canonical mapping is superseded for the six-dimension report; the legacy mapping
stays in the appendix for the four-category regression fixture). Terms are English except the source
standard's own reference tokens (FR-J05 governs report labels, not the closed code tokens).

## Group enum

`A` — pipeline development / approval + listing baseline · `Q` — periodic disclosure (filings, earnings-call notices / schedules) · `B` — refinancing · `C` — BD · `D` — M&A · `E` — quarterly earnings results (one row per release date, code `EARNINGS`)

## 1.0 code vocabulary by group

| Group | Codes |
|---|---|
| `A` | `ACCEPT`, `ADCOM`, `AD_PLAN`, `APPROVAL`, `CRL`, `CT_END`, `CT_POST`, `CT_PRIMARY`, `CT_RESULTS`, `CT_START`, `CT_STOP`, `DATA`, `DAY74`, `DISC`, `DOSE`, `DOSSIER`, `END1`, `END2`, `END3`, `ENR2`, `ENR3`, `EOP2`, `EOP2DOC`, `EXUS`, `FDA_HISTORY`, `FPI1`, `FPI2`, `FPI3`, `FULL`, `GOAL_CHANGE`, `HOLD`, `IIb`, `IND`, `IND_OK`, `IND_R`, `INSPECT`, `IPO`, `IR`, `IRB`, `IR_REPLY`, `LATE`, `LAUNCH`, `LOCK`, `MID`, `MID3`, `ODD`, `POC`, `PRE`, `PREIND`, `READY`, `RECEIPT`, `REPLY`, `RESUB`, `RESULT1`, `RESULT2`, `RESULT3`, `RPDD`, `SITE`, `STOP`, `SUB`, `UPDATE` |
| `Q` | `CALL`, `CANCEL`, `EARNINGS`, `FILING`, `PLAN` |
| `B` | `ANN`, `ATM`, `ATM_SALE`, `CHECK`, `CLOSE`, `EFFECT`, `END`, `IPO_CLOSE`, `PRICE`, `REGISTER`, `ROUNDING`, `SHOE` |
| `C` | `ACCOUNT`, `AMEND`, `CASH`, `CO_DEV`, `EARN`, `EQUITY`, `GRANT`, `INDIRECT`, `LICENSE`, `REV`, `UPDATE` |
| `D` | `BOARD`, `CLEAR`, `DELIST`, `DILIGENCE`, `FORM15`, `FORM25`, `HALT`, `HSR`, `LAST`, `LITIGATION`, `MA_ANN`, `MA_CANCEL`, `MA_CLOSE`, `MA_VOTE`, `NEGOTIATE`, `POST`, `PREM`, `PROXY`, `SUSPEND`, `TERMS`, `UPDATE` |
| `E` | `EARNINGS` |

Raw `CT_*` registry codes (`CT_POST`, `CT_START`, `CT_PRIMARY`, `CT_END`, `CT_RESULTS`, `CT_STOP`) stay
in `events[].code` as-is. Reference codes from the 1.0 vocabulary — `DATA`, `FDA_HISTORY`, `CALL`,
`PLAN`, `NEGOTIATE`, `REV`, `EXUS`, `ATM_SALE`, `GRANT`, `ODD`, `EQUITY`, `SITE`, `AMEND`, `CLEAR`,
`LITIGATION` — are ordinary 1.0 codes (not a non-canonical bucket). `UPDATE` appears in `A` · `C` · `D`.
A code outside the table fails validation for its group.

## Event fields (1.0)

`id` · `group` · `code` · `label` · `stage` · `project` · `phase` · `round` · `deal` · `actual` ·
`actualText` · `announcement` · `target` · `timeET` · `basis` · `note` · `source` · `source2`;
optional `alsoProjects` (array of related program ids) · `approvalId` (multiple paths sharing one
approval fill the same id) · B-group `kind` · `periodAmount` · `originalGroup` (a group re-grouped in
1.0, e.g. an E event extracted from Q keeps `originalGroup: "Q"`). `stage` is the 1.0 stage label
(free text); the four-category DD stage numbering is legacy.

`basis` — the evidence basis label (e.g. the source standard's basis text); `source2` — a second
source URL; `timeSource` — the URL backing `timeET`.

## B-group `kind`

`kind` ∈ `FO` · `PIPE` · `ATM` · `IPO` · `OTHER`; when blank it defaults from `deal`: prefix `FO` →
`FO`, prefix `P0` → `PIPE`, prefix `ATM` → `ATM`, `IPO` → `IPO`, else `OTHER`.

## `netM` / `periodAmount`

`netM` — a single transaction's final net amount; `periodAmount` — a period's independent net total.
The two are mutually exclusive on one row (`netM` and `periodAmount` both set fails validation). B
group: `kind` in `FO` / `PIPE` / `ATM` / `IPO` / `OTHER`; C group confirmed cash summaries use
`CASH` with `periodAmount`. Amounts are USD millions; unknown = null.

### `listingType` enum

`IPO` · `de-SPAC` · `reverse_merger` · `spin_off`

## Legacy four-category canonical enum (frozen — SC-020 regression path only)

The four-category path (`validate_company_json`, SC-020 澄屿 fixture) keeps the frozen canonical enum
and the `CT_*` → canonical mapping below; the six-dimension report does not use it.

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

## CT registry → canonical mapping (legacy four-category only)

| Registry code | Canonical code |
|---|---|
| `CT_POST` | `DISC` |
| `CT_START` | `FPI{phase}` (`FPI1` / `FPI2` / `FPI3`) |
| `CT_PRIMARY` / `CT_END` | `END{phase}` (`END1` / `END2` / `END3`) |
| `CT_RESULTS` | `RESULT{phase}` (`RESULT1` / `RESULT2` / `RESULT3`) |
| `CT_STOP` | `HOLD` |

Phase-4 registry milestones map to the phase-3 code family (`FPI3` / `END3` / `RESULT3`) with `note`
carrying `phase_4` — no phase-4 code family is added.

## Non-canonical reference codes (legacy four-category only)

In the four-category path codes outside the legacy enum (e.g. `DATA`, `FDA_HISTORY`, `NEGOTIATE`,
`PLAN`, `CALL`, `UPDATE`, …) are a narrative note bucket, never accepted as `events[].code`. In the
1.0 vocabulary they are ordinary codes (see the table above).

## Stage vocabulary (legacy four-category only)

`stage` carries the four-category DD stage numbering for A-group pipeline events — `4.1`–`4.8` (IND),
`5.1`–`5.8` (Phase I–III), `5.9`–`6.4` (submission), `6.5`–`6.12` (decision) — the transaction stage
label for B/C/D, the fiscal-period label (`YYYY Qn`) for Q, and `baseline` for the listing baseline.
