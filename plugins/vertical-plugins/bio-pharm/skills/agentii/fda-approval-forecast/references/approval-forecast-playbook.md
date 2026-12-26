# fda-approval-forecast — Approval Forecast Playbook

The step-by-step method behind the skill body (spec 055 FR-G01, FR-G05, FR-G09, FR-G11, FR-G12,
FR-G13, FR-G16).

## 1. The judgment record (six-dimension problem contract, FR-G13)

Before modeling, declare: **target** (approval · trial outcome · phase transition · company
pipeline success) · **unit** (asset × indication / application / portfolio) · **timing**
(pre-Phase II · pre-Phase III · filing · pre-PDUFA) · **label** (approval vs CRL vs withdrawal) ·
**population** (modality · therapeutic area · sponsor size · era) · **decision use** (go/no-go ·
capital allocation · catalyst trading · portfolio construction). Record the `as_of` date.

A judgment carries: stage (`pre_application` | `decision`), decision_key, `as_of_date`, modality,
probability (or NULL), `factors`, `precedent_set`, `falsifier`, `view_state`, `model_version`.

## 2. Anchor selection

1. Call `search_approval_base_rates` with the layer-supported dimensions: application type,
   submission class, review priority, orphan/NME, biologic/generic, sponsor (indication only with
   an unambiguous join).
2. Read `stratum_used` and `widening_path`. Name every `dimension_unavailable` (division, phase).
3. Check the precedent count: >=5 verified outcomes required.
4. Classify an AdCom case's ambiguity archetype (`get_adcom_decision`) before choosing an
   `adcom_conditional` anchor; below the pooled floor fall back to the unconditional stratum.

For `pre_application`, the anchor is the phase-transition stratum (phase × indication × modality),
with the derivable cohort (candidate assets · resolvable outcomes · linkage method) stated before
any probability.

## 3. Six factors as adjustments

Each factor: `direction` (`supports` / `argues_against` / `neutral`), `magnitude_logodds`,
`evidence` with citation, `evidence_grade` (k, heterogeneity, RoB, registry coverage,
publication-bias risk); efficacy / safety / label-scope claims also carry `causal_heterogeneity`
(estimand + comparator, subgroup heterogeneity, E-value / negative-control sensitivity).
Missing evidence is `gap: "…"` or `coverage_gap`, never a silent zero.

## 4. Probability

`logit(p) = logit(anchor) + Σ factor adjustments` through the declared link function. The
deterministic layer's output is the probability; the LLM holistic view is a separate `[VIEW]`
cross-check only. Then compute an interval (conformal where available) and — where the caller
declares a threshold — the decision-value readout (`decision_threshold` / `harm_ratio`,
`evidence_n`).

## 5. Ledger write (record_approval_forecast)

- Write **only** through `record_approval_forecast` (append-only, immutable per
  `(decision_key, as_of_date)`; a newer `as_of_date` supersedes).
- `view_state='no_view'` ⇒ `probability=NULL`; `stated` requires a numeric probability.
- Non-null probability ⇒ `precedent_set` with >=5 verified outcomes.
- `falsifier` is required and mechanically checkable (metric + threshold + source).
- Anatomy validation rejects `missing_evidence_grade`, `missing_causal_heterogeneity`,
  `missing_anchor_detail`, returning a typed error — fix and re-submit; a duplicate returns
  `already_recorded` (never retry — supersede with a newer as_of).

## 6. Read-back and scoring

Read the ledger through `search_approval_forecasts`. Outcomes live in `gold.regulatory_events`
(approval / CRL / withdrawn); they are **scored against** the judgment, never merged into it.
`scored_outcome` is NULL while pending — `pending` is never a value. A pending outcome never
enters a base-rate numerator.

## 7. Two-phase AdCom outcomes

State per precedent cited how many have a **verified** outcome versus a **pending** one; never
present a pending or deferred record as an outcome (FR-G08).

## 8. Validation (FR-G12(d))

Rolling-origin with as-of dates only; leave-one-meeting-out; Brier / log loss + calibration
slope/intercept with bootstrap CIs; recognition probe; post-cutoff; prospective stream (>=24h
lead). Validation stack: calibration-drift monitoring (CUSUM / change-point), conformal intervals,
competing-risks time-dependent metrics (pending = censoring). AUC is auxiliary, not the target.
