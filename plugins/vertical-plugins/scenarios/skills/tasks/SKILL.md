---
name: tasks
description: "Decompose the plan into research tasks — one task per ticker × skill × mode, grouped by pillar, [P]-marked by the different-files-and-no-incomplete-deps rule, with source-refs. mode: all expands to N tasks at generation, never exists as one task (Q79)."
role: kit
market_data_stage: none
---

# agentii.tasks

## Task identity (Q79)

**One task = `ticker × skill × 单个 mode`.** `--mode=all` is a generation-time
expansion — it never exists as a single task (matching `validate-mode-syntax.py`'s
`all` reserved rule). Pre-M1: mode is `default` for the 53/62 skills without
`references/modes.md`; Depth-Tier Light falls back to the tier's explicit skill
list until `essentials_modes` exists.

## Format (plan contract)

`- [ ] T### [P] [pillar] TICKER × SKILL × MODE — purpose (src: pillar-id)`

- `[P]` = different files **and** no incomplete deps; `_cross/` synthesis tasks are
  never `[P]`.
- Every task carries a `src:` ref — traceability survives into converge (Q26).
- `tasks.md` is **strictly append-only** thereafter.

## Invocation

```bash
# Resolve the kit root first — contracts/kit-root.md. The kit's scripts do NOT ship
# with the skills, so never assume the CWD is the checkout.
KIT=""
# 1. explicit override; 2. workspace-local kit (walk-up, FR-E08(c)); 3. plugin kit
if [ -n "${AGENTII_KIT_ROOT:-}" ] && [ -f "$AGENTII_KIT_ROOT/scripts/agentii_cmd.py" ]; then KIT="$AGENTII_KIT_ROOT"; fi
if [ -z "$KIT" ]; then d="$PWD"; while [ "$d" != "/" ]; do
  [ -f "$d/.claude/agentii-kit/scripts/agentii_cmd.py" ] && { KIT="$d/.claude/agentii-kit"; break; }
  d="$(dirname "$d")"; done; fi
if [ -z "$KIT" ] && [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -f "$CLAUDE_PLUGIN_ROOT/kit/scripts/agentii_cmd.py" ]; then
  KIT="$CLAUDE_PLUGIN_ROOT/kit"; fi
# 4. HOME pointer / checkout fallbacks; 5. checkout walk-up (dogfooding)
if [ -z "$KIT" ]; then
  for c in "$(cat "$HOME/.claude/skills/.kit-root" 2>/dev/null)" \
           "$(cat "$HOME/.claude/skills/agentii/.kit-root" 2>/dev/null)" \
           "$HOME/.claude/agentii-kit"; do
    [ -n "$c" ] && [ -f "$c/scripts/agentii_cmd.py" ] && { KIT="$c"; break; }
  done
fi
if [ -z "$KIT" ]; then d="$PWD"; while [ "$d" != "/" ]; do
  [ -f "$d/scripts/agentii_cmd.py" ] && { KIT="$d"; break; }; d="$(dirname "$d")"; done; fi
[ -n "$KIT" ] || { echo "agentii kit not found — see contracts/kit-root.md" >&2; exit 1; }

python3 "$KIT/scripts/agentii_cmd.py" tasks --thesis theses/001-ai-semiconductors --spec theses/001-ai-semiconductors/spec.md
```

Gate 3 (after tasks, informational) shows task count × cost estimate.

## Data Boundary

**data-free — must not research** (FR-E08(d)): this skill reads and writes workspace files only; it calls no MCP data tools and must not substitute WebSearch/WebFetch or model memory for agentii data.
