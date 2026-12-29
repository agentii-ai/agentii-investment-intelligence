---
name: constitution
description: Scaffold and amend the L1 Investment Constitution — core-gate ratification (five risk caps + three budgets + regime; FR-E08(n)), documented defaults for everything else, the propose-and-confirm flow (propose core values from workspace context for one user confirmation), SemVer bump rules, Sync Impact Report, MINOR/MAJOR re-examination dispatch after the gate-5 budget confirm. Thesis creation stays refused until the core gate is satisfied (Q83) unless `specify --draft`.
role: kit
market_data_stage: none
---

# agentii.constitution

## Bootstrap (empty workspace, Q83)

Scaffolds `constitution.md` (prose, SemVer footer, Sync Impact Report slot) +
`constitution.yaml` (arity constraints, budgets, drift thresholds) +
`assumptions.yaml` + `value-checks.yaml` + `taxonomy.yaml`.

**The ratification gate is the CORE gate (FR-E08(n), 2026-12-29 Round 11)**:

- the five hard risk caps of `constitution.yaml` — `max_single_position_pct` ·
  `max_binary_catalyst_pct` · `max_stop_loss_pct` · `max_sector_concentration_pct` ·
  `max_macro_exposure_pct`
- the three budgets — `max_concurrent_subagents` · `max_tasks_per_day` ·
  `max_active_theses`
- the regime declaration — `regime.declared`

Everything else (macro detail, sector preferences, research scope, methodology, the
assumptions ledger, drift-trigger basis) is written by scaffold as a **documented
default** — not an `[ALL_CAPS]` placeholder — and is editable later via `amend`.
`constitution_pin: unratified` is legal until ratification; `specify --draft` /
`--allow-unratified` creates a draft thesis while unratified (FR-E08(j)).

## Propose-and-confirm (user lets the agent fill the gate values)

The `constitution` skill reads the workspace context (topic / tickers / size) and
**proposes the core value set** — the five risk caps, the three budgets and the
regime. It does NOT write the values silently: it presents the proposal for **one
user confirmation**; on confirmation it writes the values back (`constitution.yaml`),
bumps the constitution to a real SemVer (`amend`), and ratifies — the core gate then
passes and `specify` works.

## Bump rules (Q33 — written in, not advisory)

| bump | meaning | consequence |
|---|---|---|
| MAJOR | a principle removed or incompatibly redefined | `stale` + gate-5 → dispatch re-examination |
| MINOR | a principle added or substantially extended | `stale` + gate-5 → dispatch re-examination |
| PATCH | wording only | **nothing** |

Mislabeling a substantive change as PATCH is the one social failure this mechanism
cannot self-correct — the Sync Impact Report (`old → new`, changed principles,
deferred TODO) makes the diff visible to review.

## Re-examination dispatch (Q33 A+)

MINOR/MAJOR → all `constitution_pin`-older theses marked `stale` → **budget report
first** (affected theses × pillars) → human confirms via gate 5 → dispatch. Scope
is bounded by the Sync Impact Report (only pillars depending on amended principles).

## Invocation

```bash
# Resolve the kit root first — contracts/kit-root.md. The kit's scripts do NOT ship
# with the skills, so never assume the CWD is the checkout.
KIT=""
for c in "${AGENTII_KIT_ROOT:-}" \
         "$(cat "$HOME/.claude/skills/agentii/.kit-root" 2>/dev/null)" \
         "${CLAUDE_PLUGIN_ROOT:-}"; do
  [ -n "$c" ] && [ -f "$c/scripts/agentii_cmd.py" ] && { KIT="$c"; break; }
done
if [ -z "$KIT" ]; then d="$PWD"; while [ "$d" != "/" ]; do
  [ -f "$d/scripts/agentii_cmd.py" ] && { KIT="$d"; break; }; d="$(dirname "$d")"; done; fi
[ -n "$KIT" ] || { echo "agentii kit not found — see contracts/kit-root.md" >&2; exit 1; }

python3 "$KIT/scripts/agentii_cmd.py" constitution scaffold --workspace /path/to/workspace
python3 "$KIT/scripts/agentii_cmd.py" constitution amend --workspace /path/to/workspace --bump minor --note "..."
```
