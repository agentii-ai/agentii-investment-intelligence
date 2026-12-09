---
description: Investment thesis pitch deck — deck-spec v2.2, 8-12 slides per ten minutes, native PPTX with sourced footers
argument-hint: <TICKER> [--mode=<slug>] [--peers=<T1>,<T2>]
---

## Workflow

1. Validate ticker argument.
2. Delegate to the `pitch-deck` skill bundled under `models-and-pitches`.
3. Return the structured deliverable produced by the skill. Primary output is the native deck `{ticker}/{YYYY-MM-DD_HHMM}_pitch-deck_{affix}.pptx` built by `scripts/office_cli.py build-pptx`; the Markdown companion `{ticker}/{YYYY-MM-DD_HHMM}_pitch-deck_{affix}.md` is the degraded fallback when the Office kernel cannot run.

> See [Mode syntax](../../../docs/commands/MODE_SYNTAX.md) for `--mode=` / `--modes=` / `--peers=` invocation rules.
