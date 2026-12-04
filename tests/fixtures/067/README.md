# Spec 067 fixtures

One positive and one negative fixture per registered check. The calibration meta-test
(`tests/test_gate_calibration_067.py`) reads `validation_gate.CHECK_REGISTRY`; a missing pair fails.

| Check id | Positive | Negative |
|---|---|---|
| `g1.artifact` | `gate/positive/clean.md` | `gate/negative/facts_count_mismatch.md` |
| `check45.counts` | `gate/positive/clean.md` | `gate/negative/facts_count_mismatch.md` |
| `figure.value` | `gate/positive/clean.md` | `gate/negative/figure_mismatch.md` |
| `figure.independence` | `gate/positive/clean.md` | `gate/negative/figure_single_source.md` |
| `temporal.period` | `gate/positive/clean.md` | `gate/negative/temporal_5_02.md` |
| `source_evidence.complete` | `source/positive/complete.json` | `source/negative/missing_version.json` |
| `source_set.audit` | `source/positive/source_set.json` | `source/negative/source_set_empty.json` |

Temporal fixtures live under `temporal/`. Count fixtures live under `count/` (sentence and atomic-record
forms). `decision/graph.json` is the PROV-O graph; promotion fixtures are inline in the tests because they
are pure data, not artifacts.
