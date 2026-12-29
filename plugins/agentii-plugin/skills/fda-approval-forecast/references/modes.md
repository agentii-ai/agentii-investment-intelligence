# fda-approval-forecast — Analyst Mode Definitions

Derived from the skill's own methodology structure (scripts/mode_backfill.py, spec 046 M1).

### Mode: decision

**Objective**: Decision-stage approval-probability judgment for a pending application (NDA/BLA/
sBLA, 510(k)/PMA/De Novo, vaccine BLA) — base-rate anchor, six-factor anatomy, ledger write.

### Mode: pre-application

**Objective**: Pre-application judgment for a Phase II/III asset with no FDA application on file —
phase-transition stratum anchor, derivable-cohort measure, explicit gaps at factors 3/4/6.

### Mode: score

**Objective**: Review existing ledger rows (`search_approval_forecasts`) and score them against
the outcome layer; never edit a prior judgment.
