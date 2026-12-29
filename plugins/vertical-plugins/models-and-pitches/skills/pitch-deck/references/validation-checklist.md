# Pitch Deck — Validation Checklist (deck-spec v2.2)

Expanded version of `## Validation Gates` with per-gate remediation steps. The kernel
enforces these; a hand-written deck that skips the kernel is not conformant.

1. **skeleton**: every content slide declares a normative `archetype`; the deck follows
   `title_thesis → company_snapshot → industry_context → business_overview → 3–6 × pillar
   → catalyst → valuation/financials → comparison → risk_rebuttal → returns_ask →
   disclaimer`. `industry_context`, `business_overview` and `comparison` are optional;
   `valuation`/`financials` share one slot; every other archetype is required.
 - *Remediation*: `pitch-skeleton` names the missing, reordered or misplaced slide. Add
   the required page or move it; do not add an executive summary page.
2. **budget**: 8–12 counted slides for a ten-minute pitch (`slide_budget.minutes`);
   appendix and the full disclaimer are excluded.
 - *Remediation*: `pitch-skeleton` reports the counted total. Cut or merge content; never
   shrink the declared budget to fit the deck.
3. **title**: every content title is one sentence of at most **12 words**.
 - *Remediation*: `pitch-skeleton` names the slide and word count. Rewrite as an
   assertion, not a label.
4. **argument**: 3–6 pillars each bound to an `evidence_refs` entry; 1–3 catalysts each an
   event-bearing block with `observable_event` and a `near`/`medium`/`long` `horizon`;
   exactly one two-column `risk_rebuttal` page with 1–2 risks; one `returns_ask` with
   target price, upside, time horizon and action.
 - *Remediation*: `pitch-argument` names the slide and the missing field. Bind the
   evidence, add the event/horizon, use the two-column Risk/Rebuttal table, or complete
   the `ask` object.
5. **rubric**: `pitch_rubric` records all five FR-085 dimensions
   (`thesis_clarity`, `evidence_quality`, `catalyst_specificity`, `valuation_rigor`,
   `risk_handling`); `falsification` is optional. A partial block is `incomplete`.
 - *Remediation*: `pitch-rubric` warns with the missing dimension. Score the deck against
   the corpus anchors; the kernel never invents a score.
6. **page contracts**: `title_thesis` carries `consensus_contrast`; `valuation` carries
   `valuation_method` and `assumptions`; a pillar uses three evidence points; at least one
   catalyst is near or medium horizon; `financials` shows 3 historical + 2 forecast years.
 - *Remediation*: advisory `pitch-rubric` warnings; fix before presenting.
7. **exhibits**: every content slide has at least one native exhibit — a table, a native
   chart, or a rendered block (`kpi_cards`, `timeline`, `diagram`). Bullets alone are not
   an exhibit. A multi-exhibit slide names one primary `exhibit_ref` and carries one trace
   per exhibit.
 - *Remediation*: `deck-argument`/`traceability` name the slide. Add a native exhibit or
   the missing trace; never use a screenshot.
8. **sources**: every exhibit carries a real source footer; `Source: not supplied` fails.
 - *Remediation*: `source` names the slide. Add the model or filing citation.
9. **design**: every colour, font and type size resolves to 072's design tokens at the
   4/3 scale; required zones (nav, title, takeaway, exhibit, source, page) are present;
   the 072 side-by-side passes.
 - *Remediation*: `design-conformance` names the undeclared value or missing zone. Use a
   token role; never a custom colour.
10. **compatibility**: structural validation passes and PowerPoint opens with no repair.
 - *Remediation*: `office-compat`/`structure` name the package defect. Rebuild; do not
   patch the zip by hand.
