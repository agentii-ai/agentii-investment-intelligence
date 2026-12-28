# Legacy — 055 `company_lifecycle` 077 view model + template (retired, not shipped)

Retired by spec 055 clarify 2026-12-28 Round 5: **Biotech Stock Review 1.0 supersedes the
four-category standard and the 077 template/view model**.

- Per-company JSON = the Biotech Stock Review 1.0 data JSON (`contracts/company-lifecycle-data-json.md`,
  adopted verbatim); the 1.0 generator (`review.html` · `prepare.js` · `generate.cjs`) lives in
  `plugins/vertical-plugins/bio-pharm/skills/agentii/company-lifecycle-report/assets/biotech-stock-review/`.
- The `agentii-company-lifecycle-view/1` shared view-model contract
  (`specs/055-med-pharm-vertical/contracts/company-lifecycle-view-model.md`) and these copies
  (`assets/templates/` · `scripts/company_lifecycle/view_model.py` · `html_report.py`) are kept in
  the repo for the four-category legacy path only.
- The four-category fields remain a subset of the six-dimension schema; `golden-5ticker` stays the
  legacy four-category fixture (`fixtures/golden-5ticker/`).
