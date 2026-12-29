# company-lifecycle-report — Analyst Mode Definitions

Derived from the skill's own methodology structure (scripts/mode_backfill.py, spec 046 M1).

### Mode: full-lifecycle

**Objective**: The default listed-company review — IPO first trade to delisting: boundary &
window, four-cross-section pipeline matrix, four-group event calendar, pending-verification list
and the computed measures.

### Mode: observation-date

**Objective**: The same review as of an earlier observation date — only facts disclosed
(`announcement`) by that date are visible.

### Mode: ct-only

**Objective**: Private-company CT-only variant — per-pipeline table, stage bands, approvals via
`fda_approval_event.company_id`; SEC-derived sections emit `coverage_gap`.
