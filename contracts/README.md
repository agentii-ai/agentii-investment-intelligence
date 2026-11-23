# 073 Office contracts (kit mirror)

Normative source: `specs/073-financial-xlsx-pptx/contracts/`.

The six JSON Schemas below are copied byte-for-byte from the spec and validated as
JSON Schema Draft 2020-12 by `tests/test_contracts.py`. Edit the spec copy first, then
re-copy; the test fails on divergence.

| Schema | Spec contract version | Purpose |
|---|---|---|
| `workbook-spec.schema.json` | v2.0 | Declarative XLSX build spec: formulas, origins, as-of, Checks, Sources/Audit, construction notes |
| `deck-spec.schema.json` | v2.0 | Declarative native PPTX deck spec: arguments, trace refs, speaker-note traces |
| `office-manifest.schema.json` | v1.0 | Provenance, gate status and staleness record for every delivered `.xlsx`/`.pptx` |
| `design-tokens.schema.json` | v1.2.0 | Shared 072/073 token document (gold/navy/cream, type scale, 4/3 scale) |
| `vertical-profile.schema.json` | v1.0 | Vertical Office readiness profile (tiers V0–V3, use scenarios, pilots, migration) |
| `benchmark.schema.json` | v1.0 | Workflow-derived benchmark tasks, scorecards, aggregates and cost-regression status |

Interface contracts (prose): `office-cli.md`, `office-gates.md`, `xlsx-index.md`,
`pptx-native-deck.md` — also in `specs/073-financial-xlsx-pptx/contracts/`.
