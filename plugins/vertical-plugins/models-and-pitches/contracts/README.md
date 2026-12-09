# Contracts moved

The frozen `pptx_spec` and `xlsx_spec` v1.0 schemas were retired on 2026-12-07.
They were unused by the kernel and contradicted the normative spec 073 contracts
(FR-081: one deck grammar; the kernel rejects `spec_version: "1.0"`).

Author and validate against:

- `agentii-investment-intelligence/contracts/deck-spec.schema.json` — deck-spec v2.2
  (v2.0/v2.1 remain readable; pitch-deck requires v2.1 or v2.2)
- `agentii-investment-intelligence/contracts/workbook-spec.schema.json` — workbook spec

The spec-repo copies are `specs/073-financial-xlsx-pptx/contracts/` and are byte-identical
to the kit mirrors (checked by `tests/test_contracts.py`).
