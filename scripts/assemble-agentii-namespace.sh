#!/usr/bin/env bash
# assemble-agentii-namespace.sh — collate vertical skills into the agentii meta-plugin.
# Phase 23 — FR-014d, FR-014h; spec 055 FR-E08(a)/(b)/(c)/(e)/(f) (2026-12-29 Rounds 8–10).
# Compatible with bash 3.2+ (macOS default).
#
# The single build command for the skills package:
#   1. Enumerate the FLAT skills/<name>/SKILL.md across every vertical (FR-E08(a))
#   2. Validate each analysis skill's sections; fail on a name collision
#   3. Copy every skill as REAL FILES into plugins/agentii-plugin/skills/<name>/
#      (never a relative symlink — a copied plugin cache dangles, FR-E08(f))
#   4. Sync the plugin-root kit (FR-E08(c)): <plugin>/kit/ carries the repo-relative
#      kit subset (scripts, contracts, templates, data-tools, style.md,
#      skill-registry.yaml, plugins/vertical-plugins/scenarios/{templates,presets,
#      report-types}) so the `$CLAUDE_PLUGIN_ROOT/kit` candidate resolves without
#      a checkout
#   5. Verify — meta skills == disk skills; zero symlinks under plugins/; no plugin
#      ships commands/ (FR-E08(b): the local-copy channel is the single /agentii:*
#      surface); `gen-agentii-commands.py --check` is clean
#
# Usage: bash scripts/assemble-agentii-namespace.sh [--check]
#   --check  verify only — write nothing; exit 1 on any drift (CI; FR-E08(e))

set -eu

CHECK=0
for arg in "$@"; do
  case "$arg" in
    --check) CHECK=1 ;;
    -h|--help) sed -n '2,23p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
META_PLUGIN="${REPO_ROOT}/plugins/agentii-plugin"
META_SKILLS_DIR="${META_PLUGIN}/skills"

# ALL 14 verticals — and note the count, because this list has been wrong twice.
#
# spec 039 US6 (T077) fixed a hardcoded list of 5: 3 pre-existing verticals
# (macro-strategy, options-derivatives, portfolio-strategy) had never been assembled.
# The fix enumerated 13 and its own comment said "all 12" — while the disk held 14.
# **`scenarios` was absent**, so the 10 spec-046 kit skills never reached the
# meta-plugin: `agentii-plugin/skills/` carried 70 entries against 80 skills.
#
# The omission was invisible for the same reason the orphan directories were: every
# count in this repository was self-consistent about 70, and nothing compared the
# list against the disk. Check 50 now fails on a namespace directory with no
# SKILL.md; this list is checked by the disk-vertical comparison below.
VERTICALS="equity-research-core business-intelligence industry-analysis models-and-pitches quantitative-analysis macro-strategy options-derivatives portfolio-strategy idea-generation risk-and-psychology trading-as-business technical-analysis bio-pharm scenarios"
# Naming convention (spec 052): same-name sector adaptations use {base}-{sector}
# suffixes (e.g., earnings-preview-med), so the meta namespace stays collision-free.

# The kit subset that ships at each plugin root (FR-E08(c)). Repo-relative paths are
# preserved inside <plugin>/kit/ because kit scripts resolve `ROOT/<path>` from their
# own location (ROOT = parents[1] of scripts/…).
KIT_PATHS="scripts contracts templates data-tools style.md skill-registry.yaml plugins/vertical-plugins/scenarios/templates plugins/vertical-plugins/scenarios/presets plugins/vertical-plugins/scenarios/report-types"
KIT_REL="kit"

TMPFILE="$(mktemp)"
trap 'rm -f "$TMPFILE"' EXIT

drift=0

echo "=== agentii namespace assembly ==="

# ── Step 1: enumerate the flat skills ────────────────────────────────────────
echo "--- Enumerating skills ---"
count=0
vert_count=0
for vertical in $VERTICALS; do
  vertical_skills_dir="${REPO_ROOT}/plugins/vertical-plugins/${vertical}/skills"
  if [ ! -d "$vertical_skills_dir" ]; then
    echo "WARNING: ${vertical}/skills/ not found, skipping."
    continue
  fi
  vert_count=$((vert_count + 1))
  for skill_dir in "$vertical_skills_dir"/*/; do
    [ -d "$skill_dir" ] || continue
    skill_name="$(basename "$skill_dir")"
    if [ "$skill_name" = "agentii" ]; then
      echo "ERROR: ${vertical}/skills/agentii/ exists — nested skill namespaces are"
      echo "       forbidden; Claude Code 2.1.x discovers only flat skills/<name>/ (FR-E08(a))."
      exit 1
    fi
    skill_file="${skill_dir}SKILL.md"
    if [ ! -f "$skill_file" ]; then
      echo "ERROR: ${skill_dir} has no SKILL.md — orphan dir in the skill namespace."
      exit 1
    fi
    # Check for collisions (strict — {base}-{sector} naming keeps it collision-free)
    existing="$(grep "^${skill_name} " "$TMPFILE" 2>/dev/null || true)"
    if [ -n "$existing" ]; then
      other_vert="$(echo "$existing" | awk '{print $2}')"
      echo "ERROR: Name collision: '$skill_name' exists in both '$other_vert' and '$vertical'"
      exit 1
    fi
    echo "${skill_name} ${vertical}" >> "$TMPFILE"
    count=$((count + 1))
  done
done

echo "Found $count skills across $vert_count verticals."
if [ "$count" -lt 55 ]; then
  echo "ERROR: only $count skills found (expected >= 55) — layout changed? (FR-E08(a))"
  exit 1
fi

# ── Step 2: validate each skill ──────────────────────────────────────────────
echo "--- Validating skills ---"
# Role-aware, and this is the reason `scenarios` was absent from VERTICALS.
#
# These three checks are TICKER-ANALYSIS checks: a sourcing skill emits output files,
# structures them, and handles its own errors. The 10 `scenarios` skills are
# workspace META-commands — they operate on specs, tasks and theses, and emit no
# ticker artifact — so they legitimately have no `## Output File`. Applied
# unconditionally, these checks fail all 10, and the only way to get a green
# assembly was to leave the vertical out of the list.
#
# So the omission was never an oversight; it was the validator's blind spot being
# worked around by hand. `check.py` already solved this properly — `_meta_role()`
# reads `role: kit|orchestrator` from the frontmatter and excludes those bodies from
# the analysis-only checks (Q25: three body types, three validators). This mirrors it.
#
# The role is read, never inferred, and only from frontmatter — so a skill cannot
# slip past by lacking the marker.
errors=0
meta_skipped=0
while IFS=' ' read -r skill_name vertical; do
  skill_file="${REPO_ROOT}/plugins/vertical-plugins/${vertical}/skills/${skill_name}/SKILL.md"

  # Q25 role dispatch: kit / orchestrator bodies are meta-commands, not analyses.
  role="$(sed -n '1,/^---$/p' "$skill_file" 2>/dev/null | awk 'NR>1 && /^---$/{exit} /^role:/{sub(/^role:[[:space:]]*/,""); print; exit}')"
  case "$role" in
    kit|orchestrator)
      meta_skipped=$((meta_skipped + 1))
      continue ;;
  esac

  # Check ## Output File presence
  if ! grep -q "^## Output File" "$skill_file"; then
    echo "ERROR: $skill_name ($vertical) missing ## Output File section"
    errors=$((errors + 1))
  fi

  # Check ## Output Structure has content
  structure_lines="$(sed -n '/^## Output Structure$/,/^## /p' "$skill_file" | sed '1d;$d' | sed '/^$/d' | wc -l | tr -d ' ')"
  if [ "$structure_lines" -lt 3 ]; then
    echo "ERROR: $skill_name ($vertical) Output Structure has $structure_lines lines (need ≥3)"
    errors=$((errors + 1))
  fi

  # Check ## Error Handling presence
  if ! grep -q "^## Error Handling" "$skill_file"; then
    echo "ERROR: $skill_name ($vertical) missing ## Error Handling section"
    errors=$((errors + 1))
  fi
done < "$TMPFILE"
if [ "$meta_skipped" -gt 0 ]; then
  echo "  ($meta_skipped meta-command(s) skipped — role: kit/orchestrator, Q25)"
fi

if [ "$errors" -gt 0 ]; then
  echo "VALIDATION FAILED: $errors error(s) found."
  exit 1
fi
echo "All $count skills validated."

# ── Step 3: assemble the meta-plugin — REAL copies, flat layout ──────────────
echo "--- Assembling meta-plugin ---"
if [ "$CHECK" = 0 ]; then
  rm -rf "$META_SKILLS_DIR"
  mkdir -p "$META_SKILLS_DIR"
  while IFS=' ' read -r skill_name vertical; do
    cp -R "${REPO_ROOT}/plugins/vertical-plugins/${vertical}/skills/${skill_name}" \
          "${META_SKILLS_DIR}/${skill_name}"
  done < "$TMPFILE"
  echo "Copied $count skills into $META_SKILLS_DIR (real files — no symlinks, FR-E08(f))."
fi

# ── Step 4: plugin-root kit (FR-E08(c)) ──────────────────────────────────────
echo "--- Syncing plugin-root kit ---"
plugin_roots=""
for v in $VERTICALS; do
  if [ -f "${REPO_ROOT}/plugins/vertical-plugins/${v}/.claude-plugin/plugin.json" ]; then
    plugin_roots="$plugin_roots ${REPO_ROOT}/plugins/vertical-plugins/${v}"
  fi
done
plugin_roots="$plugin_roots ${META_PLUGIN}"

kit_copied=0
for P in $plugin_roots; do
  if [ "$CHECK" = 0 ]; then
    rm -rf "${P}/${KIT_REL}"
    mkdir -p "${P}/${KIT_REL}"
    for kp in $KIT_PATHS; do
      mkdir -p "${P}/${KIT_REL}/$(dirname "$kp")"
      cp -R "${REPO_ROOT}/${kp}" "${P}/${KIT_REL}/${kp}"
    done
    find "${P}/${KIT_REL}" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
    find "${P}/${KIT_REL}" -name '.DS_Store' -delete 2>/dev/null || true
    kit_copied=$((kit_copied + 1))
  fi
done
if [ "$CHECK" = 0 ]; then
  echo "Synced kit/ into $kit_copied plugin roots."
fi

# ── Step 5: verify (runs in BOTH modes; --check writes nothing) ──────────────
echo "--- Verifying ---"
disk_verticals="$(cd "${REPO_ROOT}/plugins/vertical-plugins" && for d in */; do [ -f "${d}.claude-plugin/plugin.json" ] && echo "${d%/}"; done | sort)"
missing_verticals=""
for v in $disk_verticals; do
  case " $VERTICALS " in *" $v "*) ;; *) missing_verticals="$missing_verticals $v" ;; esac
done
if [ -n "$missing_verticals" ]; then
  echo "FAIL — vertical(s) on disk but not in VERTICALS:$missing_verticals"
  echo "       their skills are absent from the meta-plugin."
  drift=1
fi

# Meta skills == disk skills, byte for byte.
if [ ! -d "$META_SKILLS_DIR" ]; then
  echo "FAIL — ${META_SKILLS_DIR} missing."
  drift=1
else
  meta_count="$(ls -1 "$META_SKILLS_DIR" 2>/dev/null | wc -l | tr -d ' ')"
  extra="$(ls -1 "$META_SKILLS_DIR" 2>/dev/null | while read -r n; do grep -q "^${n} " "$TMPFILE" || echo "$n"; done)"
  if [ -n "$extra" ]; then
    echo "FAIL — meta-plugin holds extra entries not on disk: $extra"
    drift=1
  fi
  stale=""
  while IFS=' ' read -r skill_name vertical; do
    dst="${META_SKILLS_DIR}/${skill_name}"
    src="${REPO_ROOT}/plugins/vertical-plugins/${vertical}/skills/${skill_name}"
    if [ ! -d "$dst" ]; then
      stale="$stale ${skill_name}(missing)"
    elif ! diff -r -q -x '__pycache__' -x '.DS_Store' "$src" "$dst" >/dev/null 2>&1; then
      stale="$stale ${skill_name}(differs)"
    fi
  done < "$TMPFILE"
  if [ -n "$stale" ]; then
    echo "FAIL — meta-plugin skills out of date:$stale"
    echo "       run: bash scripts/assemble-agentii-namespace.sh"
    drift=1
  fi
  echo "Meta-plugin skills:   $meta_count (disk holds $count)"
fi

# No cross-plugin relative symlinks in published plugins (FR-E08(f)).
symlinks="$(find "${REPO_ROOT}/plugins" -type l 2>/dev/null | head -20)"
if [ -n "$symlinks" ]; then
  echo "FAIL — symlink(s) under plugins/ — published plugins use real files (FR-E08(f)):"
  echo "$symlinks" | sed 's/^/       /'
  drift=1
fi

# No plugin ships commands/ — the local-copy channel is the single /agentii:* surface.
for P in $plugin_roots; do
  if [ -d "${P}/commands" ]; then
    echo "FAIL — ${P}/commands exists — meta-plugin and vertical plugins ship no commands/ (FR-E08(b)/(viii))"
    drift=1
  fi
done

# Plugin-root kit present + in sync (FR-E08(c)).
for P in $plugin_roots; do
  if [ ! -f "${P}/${KIT_REL}/scripts/agentii_cmd.py" ]; then
    echo "FAIL — ${P}/${KIT_REL}/scripts/agentii_cmd.py missing (FR-E08(c) plugin-root kit)"
    drift=1
    continue
  fi
  for kp in $KIT_PATHS; do
    if [ -d "${REPO_ROOT}/${kp}" ]; then
      diff -r -q -x '__pycache__' -x '.DS_Store' "${REPO_ROOT}/${kp}" "${P}/${KIT_REL}/${kp}" >/dev/null 2>&1 || {
        echo "FAIL — ${P}/${KIT_REL}/${kp} differs from ${kp} — run assemble-agentii-namespace.sh"
        drift=1
      }
    elif [ -f "${REPO_ROOT}/${kp}" ]; then
      cmp -s "${REPO_ROOT}/${kp}" "${P}/${KIT_REL}/${kp}" || {
        echo "FAIL — ${P}/${KIT_REL}/${kp} differs from ${kp} — run assemble-agentii-namespace.sh"
        drift=1
      }
    fi
  done
done

# Command wrappers: 85 registry skills (+ alias) generated from skill-registry.yaml.
if [ -f "${REPO_ROOT}/scripts/gen-agentii-commands.py" ]; then
  if ! python3 "${REPO_ROOT}/scripts/gen-agentii-commands.py" --check; then
    drift=1
  fi
fi

if [ "$drift" != 0 ]; then
  echo "Assembly check FAILED — see above (run without --check to rebuild)."
  exit 1
fi
echo "Assembly complete — every vertical, wrapper and plugin-root kit is assembled and in sync."
