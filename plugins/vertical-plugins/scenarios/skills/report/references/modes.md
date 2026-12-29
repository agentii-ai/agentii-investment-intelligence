# report — Mode Definitions

Spec 072 FR-050: the single `author` mode is replaced by **body** and **front
matter**, and each mode is invocable independently. `validate` and `measure` are
CLI execution details, not skill modes.

### Mode: pack

**Objective**: Bundle the thesis sources and metrics into `report/report-input.md`
and evaluate every declared data surface for the declared report type.

### Mode: outline

**Objective**: Choose the argument structure before any prose — chapters, page
plan, argument → evidence, story line — in `report/outline.md`.

### Mode: body

**Objective**: Author `report/body.html` as chapters of claim headings, 2–4
evidence-backed pillars and numbered exhibits. No front matter, no summary.

### Mode: front-matter

**Objective**: Author `report/front-matter.json` LAST, pinning `body_hash`, with
the lede, 3–5 anchored Key Takeaways and What's Changed.

### Mode: assemble

**Objective**: Run the gate chain and inject the template, cover, contents page
and disclaimer; write `thesis-report.html` and the manifest.

### Mode: render

**Objective**: Chrome headless → PDF + per-page PNGs; measure real layout;
verify page count, letter geometry and overflow.
