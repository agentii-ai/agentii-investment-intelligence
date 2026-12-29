# fda-approval-forecast — Knowledge Frameworks

Original paraphrase of publicly taught approval-prediction and calibration discipline (spec 055
FR-G02, FR-G04, FR-G09, FR-G12, FR-G14). No external research text is quoted.

## The six decision factors (FR-G02)

Every judgment walks all six; each carries evidence or an explicit gap, never a silent assumption.

1. **Efficacy / endpoint adequacy** — against the standard for that indication and pathway
   (surrogate vs clinical outcome, single-arm vs randomized; `primary_outcome_details` p-value/CI,
   `has_results_posted`). `evidence_grade`: study count k, heterogeneity (I² / τ²), RoB label,
   registry coverage, publication-bias risk. `causal_heterogeneity`: estimand + comparator
   (target-trial-emulation framing where observational), subgroup heterogeneity, E-value /
   negative-control sensitivity.
2. **Safety** — profile and imbalance signals (FAERS is a spontaneous-report signal, not incidence).
3. **CMC / manufacturing / inspection** — CRL precedent.
4. **AdCom risk** — whether a panel is likely to convene, its composition, vote history on the
   same question; the AdCom record's ambiguity archetype.
5. **Precedent base rates** — the anchor: review pathway, submission class, priority status,
   orphan/NME designation, sponsor. Division, phase and indication (without an unambiguous join)
   are unavailable in the approvals layer → name them `dimension_unavailable` and widen past,
   never silently assume.
6. **Label-scope risk**.

## Ambiguity archetypes (FR-G04 / FR-G10)

The closed six-value set for why a panel was convened: `single_arm_evidence` · `endpoint_dispute` ·
`safety_imbalance` · `cmc_manufacturing` · `trial_design_sap` · `other`.

An AdCom rate anchors **only** a case classed into the same archetype — it is a conditional
sample, never an unconditional approval rate. Small-n pooling: when the archetype has <5 verified
outcomes, borrow strength from sibling archetypes by hierarchical empirical-Bayes partial pooling;
print the archetype's own count, the sibling archetypes, the pooled posterior and the shrinkage
weight — and never call a pooled rate archetype-specific. Below the floor → the unconditional
approvals anchor, with AdCom history as factor-4 evidence.

## Anchor and adjustment (FR-G09)

- Anchor type: `approval_stratum` (exact stratum used + widening) or `adcom_conditional`
  (archetype + classification basis).
- The anchor requires **>=5 verified-outcome precedents**: 1–4 are `anecdotal_precedent` (factor
  adjustments only), 0 → widen or `no_view`.
- The derivation is recomputable: anchor + each factor's direction / magnitude / evidence → the
  resulting probability. A probability whose derivation cannot be reconstructed fails SC-012.
- **No vendor PoS, market-implied probability or analyst consensus as the anchor** — a labelled
  cross-check only (FR-G06).

## The hybrid method (FR-G12)

- **LLM** extracts/structures evidence and classifies the archetype; it never outputs the final
  probability. A holistic view is `llm_view`, labelled `[VIEW]`.
- **Deterministic layer**: base-rate anchor + factor log-odds adjustments through a declared link
  function, or a trained structured-feature ML model over as-of features; every intermediate is
  written to the ledger.
- AdCom two-stage decomposition: `P(action) = P(recommendation) × P(action | recommendation)`.
- Validation stack: calibration drift (CUSUM / change-point), conformal intervals, competing-risks
  time-dependent metrics (pending = censoring, never failure); backtest rolling-origin with
  as-of dates only.

## Decision-value readout (FR-G16)

At a caller-declared threshold `pt` (or harm ratio `h = pt/(1−pt)`):
`NB = p − (1−p)·h`, `EVPI = p − max(0, NB)`, optional EVSI from a sample size. Labelled
`[DEDUCTED]`, computed at output time — an overlay on the probability, never stored back.

## Badge discipline

- `[FACT]` — sourced facts and cited rows.
- `[DEDUCTED]` — anchor arithmetic, log-odds conversion, decision-value readout.
- `[VIEW]` — the judgment and any LLM holistic view.

## Designation premium (FR-C08, 2026-12-27)

priority review / PRV, breakthrough therapy, orphan designation — a designation premium pattern (provisional — corpus-only pattern, no probability
adjustment): state which designations the asset holds and how they change the review clock or the
applicable base-rate stratum; a missing designation is stated as unknown, never assumed.

## AdCom-risk no-AdCom signal (FR-G02(4), SC-028)

The 049 `no_adcom_signal` + `no_adcom_coverage_ok` columns are adopted read-only through
`search_catalyst_calendar` rows: cite them for the AdCom-risk factor; `no_adcom_coverage_ok=false`
emits `coverage_gap`, never "no AdCom planned". Do not re-derive the no-AdCom state.

## phase_to_approval view (FR-G17)

One asset × as-of = drug–indication pair (`pre_app:{ticker}:{chembl_id}:{indication}`): the single
no-horizon approval probability (`approval_forecast_ledger`, `stage=pre_application`) beside the
four trial-level horizon rows (`ct_prediction_ledger` via `target_type` · `unit_key=nct_id` ·
horizon 6/12/24/36), all read through `search_approval_forecasts`.
