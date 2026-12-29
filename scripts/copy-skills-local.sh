#!/usr/bin/env bash
# copy-skills-local.sh
# Copies ALL skills (every vertical) into the target project's .claude/skills/<name>/,
# the 85 /agentii:<name> wrappers into .claude/commands/agentii/, and the kit into
# .claude/agentii-kit/ (FR-E08(a)/(b)/(c), 2026-12-29 Rounds 8–10).
#
# Workaround for Claude Code v2.1.143 plugin bug (GitHub issue #15178):
# Skills installed via 'claude plugin install' may not be injected into the runtime.
# Copying skills into .claude/skills/ bypasses the plugin registration system.
#
# Usage: bash scripts/copy-skills-local.sh [target-dir] [--dry-run]
#   target-dir: Optional project root (defaults to current directory)
#
# What changed with FR-E08 (spec 055, 2026-12-29):
#   * FLAT layout (FR-E08(a), U1): skills go to <target>/.claude/skills/<name>/SKILL.md.
#     Claude Code 2.1.x discovers ONLY the flat layout — the old nested
#     .claude/skills/agentii/<name>/ registered zero skills. A legacy nested install
#     left by an older copy of this script is removed on the next run (it carries the
#     old `.kit-root` marker).
#   * COMMAND WRAPPERS (FR-E08(b), U2/U7/U10): the 85 `/agentii:<name>` wrappers are
#     generated from skill-registry.yaml into commands/agentii/ and copied to
#     <target>/.claude/commands/agentii/ — the local-copy channel is the single
#     /agentii:* surface (the plugins ship no commands/). The installer warns when
#     /agentii:* wrappers already exist from another channel.
#   * KIT (FR-E08(c), U3): the kit subset is extracted from git (`git archive`) into
#     <target>/.claude/agentii-kit/, so a copied install resolves `$KIT` without a
#     checkout (workspace-local walk-up). `.kit-root` is still written next to the
#     skills as the HOME pointer fallback.
#   * A manifest (.claude/skills/.agentii-manifest) makes the prune safe in the
#     SHARED .claude/skills/ directory: only skills this installer placed are
#     ever removed.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

DRY_RUN=0
TARGET=""
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    -*) echo "unknown option: $arg"; exit 2 ;;
    *) TARGET="$arg" ;;
  esac
done
TARGET="${TARGET:-.}"

if [[ ! -d "$TARGET" ]]; then
  echo "❌ Target directory '$TARGET' does not exist"
  exit 1
fi
TARGET="$(cd "$TARGET" && pwd)"

SKILLS_SRC="$REPO_ROOT/plugins"
SKILLS_DST="$TARGET/.claude/skills"
COMMANDS_SRC="$REPO_ROOT/commands/agentii"
COMMANDS_DST="$TARGET/.claude/commands/agentii"
KIT_DST="$TARGET/.claude/agentii-kit"
MANIFEST="$SKILLS_DST/.agentii-manifest"

# The kit subset shipped to <target>/.claude/agentii-kit/ (FR-E08(c)). Paths are
# repo-relative and preserved, because kit scripts resolve `ROOT/<path>` from
# their own location.
KIT_PATHS="scripts contracts templates data-tools style.md skill-registry.yaml plugins/vertical-plugins/scenarios/templates plugins/vertical-plugins/scenarios/presets plugins/vertical-plugins/scenarios/report-types"

if [[ "$DRY_RUN" == "1" ]]; then
  echo "── DRY RUN — nothing will be written ──"
fi

# ── The /agentii:* duplicate-channel warning (FR-E08(b)/(viii)) ──────────────
#
# The local copy is the single /agentii:* surface; a plugin that still ships
# commands/ (or a user-level ~/.claude/commands/agentii from an older install)
# registers the same names twice. Warn before overwriting.
if [[ -d "$COMMANDS_DST" ]]; then
  existing_wrappers="$(find "$COMMANDS_DST" -maxdepth 1 -name '*.md' 2>/dev/null | wc -l | tr -d ' ')"
  if [[ "$existing_wrappers" -gt 0 ]]; then
    echo "⚠️  $existing_wrappers existing /agentii:* wrapper(s) at $COMMANDS_DST will be replaced."
    echo "   If they came from a plugin install, remove that plugin's commands/ tree so"
    echo "   /agentii:* has ONE source (FR-E08(b): the local-copy channel is the single surface)."
  fi
fi
if [[ "$TARGET" != "$HOME" && -d "$HOME/.claude/commands/agentii" ]]; then
  echo "⚠️  $HOME/.claude/commands/agentii exists too — user-level /agentii:* wrappers"
  echo "   would duplicate this project-level set (FR-E08(b)/(viii)). Remove one."
fi

if [[ "$DRY_RUN" != "1" ]]; then
  mkdir -p "$SKILLS_DST" "$COMMANDS_DST"
fi

# ── Source inventory ─────────────────────────────────────────────────────────
SRC_NAMES_FILE="$(mktemp)"
trap 'rm -f "$SRC_NAMES_FILE"' EXIT
REF_COUNT=0
TOTAL=0
SKIPPED=0
REMOVED=0

# ── Skills — flat, every vertical, discovered never hardcoded ────────────────
for SRC_DIR in "$SKILLS_SRC"/vertical-plugins/*/skills; do
  [[ -d "$SRC_DIR" ]] || continue
  for skill_dir in "$SRC_DIR"/*/; do
    [[ -d "$skill_dir" ]] || continue
    skill_name="$(basename "$skill_dir")"
    if [[ "$skill_name" == "agentii" ]]; then
      echo "❌ nested skills/agentii/ found under $SRC_DIR — the flat layout is required"
      echo "   (FR-E08(a), U1). Run bash scripts/assemble-agentii-namespace.sh."
      exit 1
    fi
    SKILL_FILE="$skill_dir/SKILL.md"

    # Validate SKILL.md before copying (I6 fix)
    if [[ ! -f "$SKILL_FILE" ]]; then
      echo "⚠️  Skipping $skill_name: no SKILL.md found"
      SKIPPED=$((SKIPPED + 1))
      continue
    fi
    if ! grep -q "^---$" "$SKILL_FILE" 2>/dev/null; then
      echo "⚠️  Skipping $skill_name: missing YAML frontmatter"
      SKIPPED=$((SKIPPED + 1))
      continue
    fi
    if ! grep -q "^name:" "$SKILL_FILE" 2>/dev/null; then
      echo "⚠️  Skipping $skill_name: missing 'name' field in frontmatter"
      SKIPPED=$((SKIPPED + 1))
      continue
    fi

    DST_DIR="$SKILLS_DST/$skill_name"
    echo "$skill_name" >> "$SRC_NAMES_FILE"
    if [[ "$DRY_RUN" == "1" ]]; then
      TOTAL=$((TOTAL + 1))
      continue
    fi
    # FULL skill directory — references/ carries the deep methodology (2026-09-10 fix)
    rm -rf "$DST_DIR"
    cp -R "$skill_dir" "$DST_DIR"
    TOTAL=$((TOTAL + 1))
    REF_COUNT=$((REF_COUNT + $(find "$DST_DIR" -path "*/references/*" -type f | wc -l | tr -d ' ')))
  done
done

# ── Legacy nested install (.claude/skills/agentii/ — FR-E08(a)) ──────────────
if [[ -d "$SKILLS_DST/agentii" ]]; then
  if [[ -f "$SKILLS_DST/agentii/.kit-root" ]]; then
    if [[ "$DRY_RUN" == "1" ]]; then
      echo "  would remove legacy nested install: $SKILLS_DST/agentii/"
    else
      rm -rf "$SKILLS_DST/agentii"
      echo "  removed legacy nested install: $SKILLS_DST/agentii/ (FR-E08(a) — flat layout)"
    fi
  else
    echo "⚠️  $SKILLS_DST/agentii/ exists but has no .kit-root marker — leaving it alone"
    echo "   (if it is NOT yours it may be an old nested install; remove it by hand)."
  fi
fi

# ── Command wrappers — the 85 registry skills + alias (FR-E08(b)) ────────────
WRAPPER_COUNT=0
if [[ -d "$COMMANDS_SRC" ]]; then
  for w in "$COMMANDS_SRC"/*.md; do
    [[ -f "$w" ]] || continue
    wname="$(basename "$w")"
    if [[ "$DRY_RUN" != "1" ]]; then
      cp "$w" "$COMMANDS_DST/$wname"
    fi
    WRAPPER_COUNT=$((WRAPPER_COUNT + 1))
  done
else
  echo "❌ $COMMANDS_SRC missing — run scripts/gen-agentii-commands.py first"
  exit 1
fi

# ── Kit — extracted via git archive into .claude/agentii-kit/ (FR-E08(c)) ────
KIT_FILES=0
if [[ "$DRY_RUN" != "1" ]]; then
  rm -rf "$KIT_DST"
  mkdir -p "$KIT_DST"
  KIT_ARCHIVED=0
  if git -C "$REPO_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
     && git -C "$REPO_ROOT" cat-file -e "HEAD:scripts/agentii_cmd.py" 2>/dev/null; then
    if git -C "$REPO_ROOT" archive --format=tar HEAD -- $KIT_PATHS | tar -x -C "$KIT_DST"; then
      KIT_ARCHIVED=1
    fi
    if [[ -n "$(git -C "$REPO_ROOT" status --porcelain -- $KIT_PATHS 2>/dev/null | head -1)" ]]; then
      echo "⚠️  uncommitted kit changes are NOT in the git archive — commit before installing"
      echo "   if this install must carry them."
    fi
  fi
  if [[ "$KIT_ARCHIVED" == "0" ]]; then
    echo "  (git archive unavailable — copying the kit from the working tree)"
    for kp in $KIT_PATHS; do
      mkdir -p "$KIT_DST/$(dirname "$kp")"
      if [[ -d "$REPO_ROOT/$kp" ]]; then
        if command -v rsync >/dev/null 2>&1; then
          rsync -a --exclude '__pycache__' --exclude '.DS_Store' "$REPO_ROOT/$kp" "$KIT_DST/$(dirname "$kp")/"
        else
          cp -R "$REPO_ROOT/$kp" "$KIT_DST/$kp"
        fi
      elif [[ -f "$REPO_ROOT/$kp" ]]; then
        cp "$REPO_ROOT/$kp" "$KIT_DST/$kp"
      fi
    done
  fi
  find "$KIT_DST" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
  KIT_FILES=$(find "$KIT_DST" -type f | wc -l | tr -d ' ')
  if [[ ! -f "$KIT_DST/scripts/agentii_cmd.py" ]]; then
    echo "❌ the kit extraction produced no scripts/agentii_cmd.py — aborting"
    exit 1
  fi
fi

# ── The kit-root pointer (contracts/kit-root.md) ─────────────────────────────
# The HOME fallback still reads it; the workspace-local kit (above) is preferred
# by the $KIT resolver. Deliberately NOT written under --dry-run.
if [[ "$DRY_RUN" != "1" ]]; then
  printf '%s\n' "$REPO_ROOT" > "$SKILLS_DST/.kit-root"
fi

# ── Prune — manifest-scoped so the shared .claude/skills/ dir stays safe ─────
# Only names this installer previously wrote (the manifest) are candidates: a
# user's own skill in .claude/skills/ is never touched.
if [[ -f "$MANIFEST" ]]; then
  while IFS= read -r prev; do
    [[ -n "$prev" ]] || continue
    if ! grep -qxF "$prev" "$SRC_NAMES_FILE"; then
      if [[ "$DRY_RUN" == "1" ]]; then
        echo "  would remove (no upstream source): $prev"
      else
        rm -rf "$SKILLS_DST/$prev"
        echo "  removed (no upstream source): $prev"
      fi
      REMOVED=$((REMOVED + 1))
    fi
  done < "$MANIFEST"
fi
if [[ "$DRY_RUN" != "1" ]]; then
  sort -u "$SRC_NAMES_FILE" > "$MANIFEST"
fi

# The same half for the command wrappers (dedicated .claude/commands/agentii/).
if [[ "$DRY_RUN" != "1" ]]; then
  for c in "$COMMANDS_DST"/*.md; do
    [[ -f "$c" ]] || continue
    cname="$(basename "$c")"
    if [[ ! -f "$COMMANDS_SRC/$cname" ]]; then
      rm -f "$c"
      echo "  removed command (no upstream source): $cname"
      REMOVED=$((REMOVED + 1))
    fi
  done
fi

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ Copied $TOTAL skills (all verticals) to $SKILLS_DST/<name>/SKILL.md (flat)"
echo "   references/ files staged: $REF_COUNT"
echo "   skipped: $SKIPPED"
echo "   removed (no upstream source): $REMOVED"
echo "   Command wrappers: $WRAPPER_COUNT → $COMMANDS_DST/ (/agentii:<name>)"
echo "   Kit: $KIT_FILES files → $KIT_DST/ (git archive; \$KIT resolves without a checkout)"
echo "   Single unified namespace: /agentii:<skill-name>"
echo "   Type / in Claude Code to see the auto-complete menu"
echo ""
echo "   Restart Claude Code for changes to take effect."
echo ""
echo "   🔗 GitHub issue: https://github.com/anthropics/claude-code/issues/15178"
echo "   (Remove .claude/skills/<name>/ and .claude/commands/agentii/ after upgrading"
echo "    Claude Code to a fixed version)"
