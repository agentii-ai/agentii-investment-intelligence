# 073 Office benchmark

119 workflow-derived tasks (58 PE, 61 IC) over five synthetic data rooms and two firm
templates. The suite tests editable XLSX and native PPTX deliverables, not chat answers.

## Layout

- `suite.json` — task list (119 paths), data-room and template registry.
- `tasks/pe`, `tasks/ic` — one JSON task per workflow; every task has a `reference_answer`.
- `answers/` — task-derived reference answers: method, inputs, exhibit plan, objective checks
  and how the messy element is resolved.
- `data-rooms/` — 100 CC0 markdown documents per room. Every document carries an
  `As of: YYYY-MM-DD` line at or before the room cutoff (`2026-06-30`).
- `templates/` — `firm-a.xlsx`, `firm-b.pptx`, token version 1.2.0.
- `rubrics/rubric-v1.json` — the six reviewer dimensions.
- `results/` — the published representative reference run (`reference-set.json`,
  `scorecard.json`, `report.md`, `gate-b.json`).

## Running references

```bash
.venv/bin/python scripts/office_cli.py benchmark validate --suite benchmarks/073/suite.json --json
.venv/bin/python scripts/office_cli.py benchmark run --suite benchmarks/073/suite.json \
  --reference --task pe-001 --out .office/bench --json
.venv/bin/python scripts/office_cli.py benchmark score --results .office/bench \
  --suite benchmarks/073/suite.json --out .office/bench/scorecard.json --json
```

Use a scratch output (`.office/` is gitignored). Writing to `benchmarks/073/results/`
would overwrite the published evidence.

An agent run adds `--score`: the runner writes deterministic checks, reviewer-weighted totals,
cost, cache-hit rate and turns into `<task>.scorecard.json`. Every scorecard carries
`run_type`; the aggregate derives `coverage` (scored tasks vs the suite) and `sc024` from the
cards, so a reference run cannot be published as an agent benchmark. The published 11-task
run is `run_type: reference_only`, `coverage: 11/119`, SC-024 `not_run`.

The kit chooses the fixture by the task's `workflow_source` (3-statement, DCF, LBO, comps,
statement-export, scenario) and the deck plan by its deliverable class (pitch, industry,
BI, equity, bio-pharma). It builds both artifacts when a task asks for both. A reference run
proves the deterministic checks are satisfiable; it does not score agent reasoning.

A full reference sweep on 2026-11-26 (`benchmark run --suite benchmarks/073/suite.json
--all --reference`) passed **119/119** task-aware reference checks. It was written to a
scratch directory, not to `results/`; it remains `run_type: reference_only` and does not
satisfy SC-024, which requires a real executor/agent run.

## Executor contract

`run_suite(executor=...)` calls `executor(task, workdir) -> iterable[str]`. The executor is
the agent harness. It must:

1. Read `task` (the validated task document) and write deliverables under `workdir` — never
   outside it, and never with absolute paths.
2. Write `metrics.json` in `workdir` when cost is measurable:

   ```json
   {"cost": 0.42}
   ```

   `cost` is USD for the whole task. It is compared with the task's `cost_budget`; an
   over-budget task fails even when its checks pass. A missing or malformed `metrics.json`
   counts as zero cost, not as a pass for an unknown cost.
3. Return the relative paths of the artifacts it produced.

`run_task` enforces the task's `time_limit_min` (max 90) with SIGALRM on the main thread and
a post-run elapsed check elsewhere. Before the executor runs, `_as_of_violation` checks the
data-room index, every dated data-room document, and every JSON fixture; any date after the
task's `as_of_cutoff` fails the task without running it.

Resuming is the default: a completed task leaves `<task>.done.json` beside its output, and a
rerun with the same output directory skips it. A task is removed from the resume set only
when its artifacts are intentionally deleted or the output directory is recreated.

## Scoring

```bash
.venv/bin/python scripts/office_cli.py benchmark evidence \
  --suite benchmarks/073/suite.json --results benchmarks/073/results --json
```

`benchmark evidence` regenerates `scorecard.json`, `report.md`, `gate-b.json` and
`reference-set.json` from the suite and the scorecards, including `run_type`, coverage
(`tasks_scored` / `suite_tasks` / percent) and `sc024`. `benchmark score|report` accept the
same `--suite` if a single artifact is needed. The aggregate reports PE/IC category scores,
cost, cache hit rate, turns, failures and caveats. `results/reference-set.json` records which
11 of the 119 tasks were run as the published representative reference and why; the full
agent run must be recorded separately.
