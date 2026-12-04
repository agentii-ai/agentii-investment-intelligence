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
sources:
  - source_id: doc-a
    readable: false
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
---

# Source-set bypass fixture

The source set retains no usable source, but the figure claims two effective sources.
