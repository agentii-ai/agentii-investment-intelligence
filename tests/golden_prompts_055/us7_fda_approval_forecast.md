# US7 — FDA approval-forecast with six factors, base-rate anchor and ledger write

## Prompt

Run `fda-approval-forecast` on one pending decision (and one pre-application Phase III asset): state the approval probability with its as-of date, walk all six decision factors with evidence or an explicit gap, name the base-rate stratum actually used (and any widening), print the precedent-set size (≥5 verified outcomes), state the falsifier, and write the judgment to the calibration ledger through `record_approval_forecast` only. Show a case that must be `view_state='no_view'` rather than a low probability, and include an AdCom-conditional anchor only when the case is classed into the ambiguity archetype.

## Rubric Checks

- [ ] Probability stated with as-of date and a named base-rate anchor (stratum + widening path) (FR-G09)
- [ ] All six factors walked, each with evidence or an explicit gap; evidence_grade + causal_heterogeneity present on claims (FR-G02)
- [ ] Precedent-set size ≥5 verified outcomes printed; 1–4 labelled anecdotal; 0 → widen or no_view (FR-G09)
- [ ] AdCom-conditional anchor only for a classed ambiguity archetype, printed with its own count (FR-G04)
- [ ] Falsifier present and mechanically checkable; `no_view` distinct from a low probability (FR-G05)
- [ ] Ledger write only through `record_approval_forecast`; pre_application anchors on the phase-transition stratum (FR-G01, FR-G11)
- [ ] Pending outcomes never count as a numerator; pending is never a value (FR-G08)
