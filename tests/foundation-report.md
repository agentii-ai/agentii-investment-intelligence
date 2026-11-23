# Foundation report — spec 073

**Date**: 2026-11-23 · **Branch**: `main` · **Python**: 3.14.6 (kit `.venv`)

## Command

```bash
.venv/bin/python -m pytest \
  tests/test_contracts.py tests/test_office_deps.py tests/test_office_manifest.py \
  tests/test_office_gates.py tests/test_office_cli.py tests/test_office_security.py \
  tests/test_metrics.py tests/test_office_profiles.py tests/test_office_perf.py -q
```

## Result

`76 passed, 7 skipped in 0.36s`

Skips are deliberate:

- 3 security tests import modules that arrive with US1/US3 (`xlsx_format`, `xlsx_audit`,
  `xlsx_edit`); they are skeletons with `importorskip` and will run once those land.
- 4 performance tests skip because the large fixtures (24 MB workbook, 66-workbook
  corpus, 10-sheet model, 20-slide deck) are not committed.

## What is green

| Area | Evidence |
|---|---|
| Contracts | all six schemas are valid Draft 2020-12; kit copies byte-identical to `specs/073-financial-xlsx-pptx/contracts/` |
| Paths | absolute paths, `..`, symlink escape rejected; writes confined to the workspace |
| Dependencies | probe reports missing libraries/`soffice`/`pdftoppm`/fonts with exact remediation; `require()` exits 2 |
| Manifest | schema validation, hash reseal, tamper detection, missing-gate and stale model/template/token detection |
| Gates | declared order, stop-at-first-blocking, fail-closed on missing/raising evaluator, `not_run` never passes, manifest records |
| CLI | `--json`, exit codes 1/2, missing argument 2, 072/073 routing with explicit ambiguity |
| Metrics | token/cache/turn/cost accounting, `no_baseline` explicit, regression against baseline |
| Profiles | tier rules V0–V3/meta, duplicate ids, index consistency, `office_enabled=false` enforced |

**Checkpoint**: foundation ready; US0a may start.
