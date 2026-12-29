---
name: fda-approval-forecast
description: "FDA approval-forecast — the explicit approval-probability judgment for a pending decision or a pre-application Phase II/III asset (spec 055 FR-G01). Walks the six decision factors with evidence or an explicit gap, anchors the probability on a base-rate stratum with a named precedent set (>=5 verified outcomes), states the falsifier, separates 'no view' from a low probability, and logs every judgment to the calibration ledger through record_approval_forecast only."
sectors: [med.medicines_biotech, med.medical_devices]
multi_ticker_semantics: single_target
temporal_scope:
  default_quarters: 8
  max_quarters: 20
  description: "Judgment as-of date plus the decision horizon: the pending PDUFA/decision date (decision stage) or the asset's phase-transition window (pre_application); up to 20 quarters of precedent history."
allowed_tools:
  - search_approval_base_rates
  - get_adcom_decision
  - search_adcom_meetings
  - search_approval_forecasts
  - record_approval_forecast
  - get_drug_safety_signals
  - search_fda_approvals
  - get_fda_approval
  - search_clinical_trials
  - get_clinical_trial
  - search_catalyst_calendar
  - get_upcoming_pdufa
  - get_pdufa_decision
  - search_companies
  - get_company_profile
  - search_documents
  - read_source_outline
  - read_source_pages
  - search_knowledge_entries
  - search_investment_cases
  - search_by_analogue
retrieval_scope: unstructured_document_search
min_tool_diversity: 4
parameter_free: false
---

> Methodology inspired by publicly taught FDA-approval prediction and calibration frameworks; all text is an original paraphrase.

## Defaults

| Parameter | Default Value | Rationale |
|-----------|---------------|-----------|
| stage | decision | A pending application with a PDUFA/decision date; `pre_application` only on request |
| as_of | report date | The judgment is scored against what was knowable on that date |
| precedent floor | >=5 verified outcomes | Below 5 the precedents are anecdotal and never the anchor |
| anchor | approval_stratum | The approvals base-rate stratum; AdCom-conditional only by ambiguity archetype |

## Preflight

Run canonical pre-flight per `contracts/preflight.md`. MCP probe `UNREACHABLE` → stop and report (one wait; no WebSearch/WebFetch or model-memory substitute; `coverage_gap` only when MCP is up). Include the `X-Agentii-Trace` header on every tool call per `contracts/x-agentii-trace-header.md` — carry the `_run_id` from your first tool result and name yourself (and your parent, if you were spawned). Resolve the ticker/application and confirm the base-rate surface before framing any judgment.

## Triggers

- "What is the approval probability for [drug]'s NDA?"
- "Forecast the PDUFA decision for [ticker]."
- "Will [application] get approved?"
- "What are the six factors for [drug] and where are the gaps?"
- "Is an AdCom likely for [drug], and what did similar panels do?"
- "Give me a pre-application forecast for [asset]'s Phase III program."
- "Score the precedent set behind this approval judgment."
- "What would change this approval call (falsifier)?"
- "Record this approval forecast in the ledger."
- "Show the calibration ledger for [ticker]."
- "What is the decision-value readout at a 20% threshold?"
- "Compare the base rate with our variant view for [application]."

## Production Grounding

- The probability is **base-rate anchored and factor-adjusted** and its derivation is recomputable from the ledger: anchor type + stratum (or AdCom archetype), each factor's direction/magnitude/evidence, the resulting probability.
- Every one of the six decision factors carries evidence or an explicit gap; a factor may be `coverage_gap` / `dimension_unavailable`, never silently assumed.
- **Precedent sufficiency**: an anchor needs >=5 verified-outcome precedents; 1-4 are `anecdotal_precedent` and may only inform factor adjustments; 0 widens the stratum or records `no_view`.
- **`no_view` is not a low probability.** A genuinely unquantifiable case is `view_state='no_view'` with `probability=NULL` and a reason.
- The AdCom rate is a **conditional sample**: it anchors only a case classed into the same ambiguity archetype (`single_arm_evidence` · `endpoint_dispute` · `safety_imbalance` · `cmc_manufacturing` · `trial_design_sap` · `other`); subject to the >=5-verified-outcome pooled floor.
- **Falsifier** per judgment, mechanically checkable (metric + threshold + source).
- **`pre_application`** anchors on the phase-transition stratum (phase x indication x modality) and states the derivable cohort before any probability is published; factors 3, 4, 6 are explicit gaps.
- **Probability is the deterministic layer's output.** The LLM holistic view is `[VIEW]` only; a vendor PoS, market-implied probability or analyst consensus is a labelled cross-check, never the anchor.
- **Decision-value readout** (FR-G16) is `[DEDUCTED]`, computed at output time from the probability + the caller's declared threshold or harm ratio — never stored back.
- **AdCom-risk factor** reads the 049 `no_adcom_signal` + `no_adcom_coverage_ok` from `search_catalyst_calendar` by citation; `no_adcom_coverage_ok=false` → `coverage_gap`, never 'no AdCom planned' (FR-G02(4), SC-028).
- **`phase_to_approval` view** (FR-G17): one asset × as-of = the drug–indication pair (`decision_key = pre_app:{ticker}:{chembl_id}:{indication}`); read the single no-horizon approval probability (`search_approval_forecasts`, `stage=pre_application`) beside the four trial-level horizon rows (`target_type` · `unit_key=nct_id` · horizons 6/12/24/36), one falsifier, `[DEDUCTED]`, typed absence when either ledger is unloaded.
- Badge discipline: `[FACT]` sourced facts, `[DEDUCTED]` conversions, `[VIEW]` judgments.

## Data Source Priority

1. `search_approval_base_rates` — the base-rate anchor and its precedent set (with widening path, `no_stratum`).
2. `search_fda_approvals` / `get_fda_approval` — the application record (pathway, class, priority).
3. `get_adcom_decision` / `search_adcom_meetings` — AdCom risk, the ambiguity archetype and the precedent record · `search_catalyst_calendar` — `no_adcom_signal` / `no_adcom_coverage_ok` (049, read-only).
4. `get_drug_safety_signals` — the FAERS safety factor (spontaneous-report caveat).
5. `search_clinical_trials` / `get_clinical_trial` — efficacy/endpoint evidence and the trial readout.
6. `search_documents` / `read_source_outline` / `read_source_pages` — filings, transcripts, briefing documents.
7. `search_catalyst_calendar` / `get_upcoming_pdufa` — the decision date and clock type.
8. `search_approval_forecasts` — prior judgments in the ledger (never edited; a newer as_of supersedes).
9. `search_knowledge_entries` / `search_investment_cases` / `search_by_analogue` — method and precedent grounding.

## Methodology

### Retrieval Scope
unstructured_document_search

### Retrieval Strategy
1. Resolve the case: ticker, product, pathway, indication, stage, as-of date.
2. Pull the base-rate stratum via `search_approval_base_rates`; record the stratum used and any widening.
3. Pull the AdCom record (if any) and classify the ambiguity archetype; only then may an `adcom_conditional` anchor apply.
4. Walk the six factors with evidence or an explicit gap; attach an `evidence_grade` (k, heterogeneity, RoB, registry coverage, publication-bias risk) to every factor.
5. Anchor + adjust: compute the probability from the anchor plus the factor log-odds adjustments (the deterministic layer); record the resulting probability and its intermediates.
6. State the falsifier, write the judgment through `record_approval_forecast`, read it back via `search_approval_forecasts`.
7. Close with the four-block variant-perception contract (`contracts/variant-perception.md`).

### Temporal Scope
See frontmatter temporal_scope block. The judgment is point-in-time by `as_of`; a later `as_of` supersedes, never edits.

### Tool Allowlist
See frontmatter allowed_tools.

### Protocol
1. Case resolution
2. Base-rate anchor + widening
3. Six-factor anatomy
4. Deterministic probability derivation
5. Ledger write (`record_approval_forecast`) + read-back
6. Variant-perception close

## Modes

- **Decision** (default): pending application, decision-stage judgment.
- **Pre-application**: Phase II/III asset, phase-transition stratum, explicit gaps at factors 3/4/6.
- **Score / review**: read existing ledger rows via `search_approval_forecasts` and score them.

## Tool Fallbacks

| Failure | Fallback |
|---------|----------|
| `search_approval_base_rates` returns `no_stratum` | Widen the stratum (name the path); still none → `view_state='no_view'` with the reason |
| `get_adcom_decision` returns `outcome_pending` | Record AdCom risk as a conditional sample; never count a pending outcome as a numerator |
| `get_drug_safety_signals` returns `coverage_gap` | Mark factor 2 as an explicit gap; do not invent safety data |
| `search_approval_forecasts` empty | State there is no prior ledger row; never fabricate one |

## Output File

`{ticker}/{YYYY-MM-DD_HHMM}_fda-approval-forecast_{affix}.md`

## Output Structure

1. **Judgment** — probability, stage, as-of date, view_state (`stated` / `no_view`)
2. **Anchor** — anchor type, stratum (or AdCom archetype + pooled detail), widening path, precedent count
3. **Six-factor anatomy** — per factor: direction, magnitude, evidence or explicit gap, evidence_grade
4. **Probability derivation** — anchor + adjustments, the resulting probability, what would change it
5. **Falsifier** — metric + threshold + source
6. **Decision-value readout** — threshold / harm ratio, net benefit, EVPI (optional, `[DEDUCTED]`)
7. **Variant Perception** — the four-block contract
8. **Coverage Gaps** — missing surfaces / dimensions

## Variant Perception

Close with the four-block contract in `contracts/variant-perception.md`: consensus baseline (source + as-of, or "no consensus retrievable") · variant view (or "no variant view") · delta and driver · falsifier (metric + threshold + source).

## Error Handling

| Error | Fallback |
|-------|----------|
| Precedent set < 5 verified outcomes | `anecdotal_precedent`: use it for factor adjustments only, never the anchor |
| No base rate at any stratum | `view_state='no_view'` with the widening path named; never a guessed probability |
| AdCom outcome pending | `outcome_pending`; pending is never a numerator |
| Ledger write rejected (`already_recorded`) | Do not retry; a newer as_of supersedes the prior judgment |
| Ledger write rejected (`missing_evidence_grade` / `missing_causal_heterogeneity` / `missing_anchor_detail`) | Fix the factor anatomy and re-submit |

## Memory Load

See `contracts/memory-load.md`.

## Snapshot

See `contracts/snapshot-synthesis.md`.

## Final Summary (TUI)

Include ### Key Citations block with 0-10 clickable /v/ URLs.

## References

- `contracts/variant-perception.md`
- `contracts/citation-and-memory.md`
- `contracts/output-frontmatter-schema.md`
- `contracts/memory-load.md`
- `contracts/snapshot-synthesis.md`
- `contracts/preflight.md`
- `references/knowledge-frameworks.md`
- `references/approval-forecast-playbook.md`
- `references/modes.md`
