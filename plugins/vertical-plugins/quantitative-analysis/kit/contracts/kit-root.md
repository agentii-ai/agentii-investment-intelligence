# Kit-root Contract (shared include)

Where an installed skill finds the kit's `scripts/`. Every spec 046 scenario skill
(`challenge`, `clarify`, `constitution`, `converge`, `full-equity-research`,
`implement`, `plan`, `report`, `specify`, `synthesize`, `tasks`) and every skill
that runs the validation gate executes Python from the **kit** (scripts, contracts,
templates, presets, report-types, `style.md`, `skill-registry.yaml`, `data-tools`).

**Every install channel carries the kit** (FR-E08(c), 2026-12-29 Round 9 / U3):

| channel | skills | kit |
|---|---|---|
| `<target>/.claude/skills/<name>/` via `copy-skills-local.sh` | 85 (flat) | **present** — `<target>/.claude/agentii-kit/` (extracted with `git archive`) |
| `plugins/agentii-plugin/` (the published meta-plugin) | 85 (flat) | **present** — `<plugin>/kit/` |
| each vertical plugin (`plugins/vertical-plugins/<v>/`) | its vertical's skills (flat) | **present** — `<plugin>/kit/` |
| a git checkout of this repo | 85 (flat) | the checkout itself (`scripts/`, 158 tracked files) |

The kit subtree in the plugin channels is repo-relative: `<plugin>/kit/scripts/…`,
`<plugin>/kit/contracts/…`, `<plugin>/kit/plugins/vertical-plugins/scenarios/…`.
Kit scripts resolve `ROOT/<path>` from their own location (`ROOT = parents[1]` of
`scripts/…`), so the mirror resolves the same way as a checkout.

Until 2026-12-29 no install channel shipped `scripts/` at all, and every skill
assumed `CWD` was the checkout (`synthesize/SKILL.md` literally opened with
`cd agentii-investment-intelligence`). `CLAUDE_PLUGIN_ROOT` appeared zero times.
An installed skill run from a workspace directory simply failed to find its own
tooling, and the failure looked like a missing file rather than a missing dependency.

## The rule

**Resolve the kit root, then assert the script you need exists.** Never assume the
CWD, and never fall back silently.

### Step 1 — resolve

Run this before the first `scripts/…` invocation in a skill. `KIT` is the answer:

```bash
# --- resolve the agentii kit root (contracts/kit-root.md) ---
KIT=""
# 1. explicit override
if [ -n "${AGENTII_KIT_ROOT:-}" ] && [ -f "$AGENTII_KIT_ROOT/scripts/agentii_cmd.py" ]; then KIT="$AGENTII_KIT_ROOT"; fi
# 2. workspace-local kit (walk-up) — written by copy-skills-local.sh (FR-E08(c))
if [ -z "$KIT" ]; then
  d="$PWD"
  while [ "$d" != "/" ]; do
    [ -f "$d/.claude/agentii-kit/scripts/agentii_cmd.py" ] && { KIT="$d/.claude/agentii-kit"; break; }
    d="$(dirname "$d")"
  done
fi
# 3. plugin channel kit at CLAUDE_PLUGIN_ROOT
if [ -z "$KIT" ] && [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -f "$CLAUDE_PLUGIN_ROOT/kit/scripts/agentii_cmd.py" ]; then
  KIT="$CLAUDE_PLUGIN_ROOT/kit"
fi
# 4. HOME pointer (written by copy-skills-local.sh) / checkout fallbacks
if [ -z "$KIT" ]; then
  for c in "$(cat "$HOME/.claude/skills/.kit-root" 2>/dev/null)" \
           "$(cat "$HOME/.claude/skills/agentii/.kit-root" 2>/dev/null)" \
           "$HOME/.claude/agentii-kit"; do
    [ -n "$c" ] && [ -f "$c/scripts/agentii_cmd.py" ] && { KIT="$c"; break; }
  done
fi
# 5. checkout walk-up (dogfooding inside the repo)
if [ -z "$KIT" ]; then
  d="$PWD"
  while [ "$d" != "/" ]; do
    [ -f "$d/scripts/agentii_cmd.py" ] && { KIT="$d"; break; }
    d="$(dirname "$d")"
  done
fi
[ -n "$KIT" ] || { echo "agentii kit not found — see contracts/kit-root.md" >&2; exit 1; }
```

In precedence order:

1. **`$AGENTII_KIT_ROOT`** — the explicit override. Set it when several kits exist and
   you need a specific one.
2. **workspace-local kit, walk-up** — `<dir>/.claude/agentii-kit/` written by
   `copy-skills-local.sh`. A copied install resolves here **without a checkout**
   (FR-E08(c), SC-033(iii)).
3. **`$CLAUDE_PLUGIN_ROOT/kit`** — set by Claude Code when a skill runs from a plugin.
   Every plugin channel carries the kit at `<plugin>/kit/` (FR-E08(c)).
4. **HOME pointer / checkout fallbacks** — `.claude/skills/.kit-root` (the pointer
   `copy-skills-local.sh` writes; the pre-2026-12-29 nested path
   `.claude/skills/agentii/.kit-root` is still read), then `~/.claude/agentii-kit`.
5. **checkout walk-up** — the dogfooding case, where an agent is working inside the
   checkout itself.

`scripts/agentii_cmd.py` is the sentinel: it is the kit's core command module, it is
present in every kit copy, and nothing else in the world has that path.

### Step 2 — assert the script you actually need

Resolving the root is not the same as having the tool. A **stale kit copy** satisfies
Step 1 and still lacks your script — this is not hypothetical: the published marketplace
copy sat at 2.2.1 missing 9 scripts, including `render_report.py`.

```bash
[ -f "$KIT/scripts/render_report.py" ] || {
  echo "render_report.py missing from $KIT." >&2
  echo "That kit copy is stale — $KIT/scripts/ should hold the current kit." >&2
  exit 1
}
```

Then invoke through the variable, never through a bare relative path:

```bash
python3 "$KIT/scripts/render_report.py" render --thesis "$THESIS" --keep-pdf
```

## If resolution fails — stop, do not improvise

```bash
[ -n "$KIT" ] || {
  echo "agentii kit not found — see contracts/kit-root.md" >&2
  echo "Fix: re-run the installer from a checkout:" >&2
  echo "  bash ~/agentii-investment-intelligence/scripts/copy-skills-local.sh ." >&2
  echo "Or set AGENTII_KIT_ROOT to an existing kit directory." >&2
  exit 1
}
```

**A silent fallback is a defect, not a convenience.** The kit's recurring failure is a
declared mechanism returning empty success — a credential scan that blocks a write while
the caller prints `OK`; a reducer that reports `REDUCED N entries` over a write the
boundary refused; an assembler that printed `OK …/thesis-report.html` for three runs
while serving a file three edits old. A resolver that quietly picks a wrong root
reproduces that class exactly, one layer up. It must fail with the remedy in the message.

## Consequence, stated plainly

The kit ships on every channel: the local copy extracts it to
`<target>/.claude/agentii-kit/` with `git archive`; the plugin channels carry it at
`<plugin>/kit/`. A copied install therefore needs **no checkout** — the checkout is a
development convenience, not a runtime dependency. `AGENTII_KIT_ROOT` still wins when
several kits exist (risk 33: a stale kit must be overridable, and the workspace-local
kit is tried before the HOME pointer).

## Who writes the pointer

`scripts/copy-skills-local.sh`, at install:

```bash
printf '%s\n' "$REPO_ROOT" > "$SKILLS_DST/.kit-root"   # $SKILLS_DST = <target>/.claude/skills
```

It writes the **absolute** path of the checkout it ran from. Re-running the installer
rewrites it, so an upgrade that moves the checkout updates the pointer. It is the
fallback — the workspace-local kit (Step 1.2) is preferred.
