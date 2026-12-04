---
assumption_pin: 1
corpus_version: "2026-08"
as_of: "2026-09-08"
constitution_pin: "0.1.0"
skill_pin: "recent-quarter:abc"
mode: default
data_class: public
facts_count: 0
deducted_count: 0
views_count: 0
claims: []
source_evidence:
  publication_date: "2026-08-01"
  retrieval_date: "2026-09-08"
  data_as_of: "2026-06-30"
  rule_version: "FY2026-Q3"
  canonical_url: "https://www.sec.gov/Archives/example"
  content_hash: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  snapshot_ref: "snapshots/sources/example.html"
figures:
  - field: revenue
    artifact_value: 3
    source_value: 3
    source_a: "NVDA"
    source_b: "10-Q revenue table"
    population: "one table row"
    n: 1
    period: "2026Q3"
    effective_source_count: 2
    source_evidence:
      publication_date: "2026-08-01"
      retrieval_date: "2026-09-08"
      data_as_of: "2026-06-30"
      rule_version: null
      canonical_url: "https://www.sec.gov/Archives/example"
      content_hash: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      snapshot_ref: null
---

# Figure with stale evidence

The figure itself reconciles, but its own source version and snapshot are missing.
