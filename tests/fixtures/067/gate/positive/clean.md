---
assumption_pin: 1
corpus_version: "2026-08"
as_of: "2026-09-08"
constitution_pin: "0.1.0"
skill_pin: "recent-quarter:abc"
mode: default
data_class: public
facts_count: 1
deducted_count: 0
views_count: 0
claims:
  - claim_class: FACT
    text: "Revenue was $1.0B."
    citation: "https://agentii.ai/v/NVDA/c1/1"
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
    artifact_value: 1000000000
    source_value: 1000000000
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
      rule_version: "FY2026-Q3"
      canonical_url: "https://www.sec.gov/Archives/example"
      content_hash: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      snapshot_ref: "snapshots/sources/example.html"
sources:
  - source_id: doc-a
    content_hash: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    document_id: doc-a
  - source_id: doc-b
    content_hash: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    document_id: doc-b
period:
  form_type: "10-Q"
  period_role: reported
  mentions:
    - role: reported
      period_key: "2026Q3"
      page_no: 4
      page_from: 4
      page_to: 4
      node_id: "node-4"
      source_quote: "three months ended September 30, 2026"
---

# Clean fixture

Revenue was $1.0B.
