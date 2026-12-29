"""Spec 055 FR-E08 / SC-033 — skills-package installation acceptance (static).

The 2026-12-29 install fixes (Rounds 8–11; UPSTREAM-FINDINGS U1–U13 + P) are
asserted statically here and in check.py Check 56 / Check 27 / Check 50 / Check 51.
The throwaway `claude -p` discovery smoke and the evidence record live under
`specs/055-med-pharm-vertical/`.

Covered:
  (i)   flat layout — 85 skills at skills/<name>/SKILL.md, zero nested namespaces
  (ii)  85 /agentii:<name> wrappers generated from skill-registry.yaml (+ deck alias)
  (iii) a clean copy resolves $KIT to the vendored .claude/agentii-kit/ and runs
  (iv)  assemble --check clean; plugin-root kit; no symlinks in plugins/
  (viii) the local copy is the single /agentii:* surface — plugins ship no commands/
  (xii) constitution scaffold writes zero [ALL_CAPS] placeholders; core gate = 9 items
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

KIT = Path(__file__).resolve().parents[1]
SCRIPTS = KIT / "scripts"
PLUGINS = KIT / "plugins"
sys.path.insert(0, str(SCRIPTS))

import agentii_cmd  # noqa: E402


def _run_py(name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPTS / name), *args],
                          capture_output=True, text=True, cwd=str(KIT))


def test_flat_skill_layout_and_no_nested_namespace():
    skills = sorted(PLUGINS.glob("vertical-plugins/*/skills/*/SKILL.md"))
    assert len(skills) == 85, len(skills)
    assert not list(PLUGINS.glob("vertical-plugins/*/skills/agentii"))
    assert not list(PLUGINS.glob("agent-plugins/*/skills/agentii"))
    assert not list(PLUGINS.glob("agentii-plugin/skills/agentii"))
    meta = sorted(PLUGINS.glob("agentii-plugin/skills/*/SKILL.md"))
    assert len(meta) == 85


def test_meta_plugin_skills_are_real_files_not_symlinks():
    assert not [p for p in PLUGINS.rglob("*") if p.is_symlink()]
    assert (PLUGINS / "agentii-plugin" / "skills" / "dcf" / "SKILL.md").is_file()
    assert (PLUGINS / "agentii-plugin" / "skills" / "specify" / "SKILL.md").is_file()


def test_command_wrappers_cover_the_registry():
    res = _run_py("gen-agentii-commands.py", "--check")
    assert res.returncode == 0, (res.stdout + res.stderr)[-2000:]
    wrappers = sorted((KIT / "commands" / "agentii").glob("*.md"))
    assert len(wrappers) == 86, len(wrappers)  # 85 registry skills + deck alias
    reg = yaml.safe_load((KIT / "skill-registry.yaml").read_text())["skills"]
    names = {e["skill_name"] for e in reg}
    stems = {w.stem for w in wrappers}
    assert names <= stems
    assert "company-lifecycle-report" in names  # the bio-pharm 19 now have wrappers
    for w in wrappers:
        text = w.read_text(encoding="utf-8")
        if w.stem == "deck":
            assert "alias_of: report" in text
            assert "`report` skill" in text
            continue
        assert f"`{w.stem}` skill" in text, w.name
        assert f"agentii:{w.stem}" not in text, f"{w.name} self-references"


def test_plugins_ship_no_commands_directory():
    assert not (PLUGINS / "agentii-plugin" / "commands").exists()
    assert not list(PLUGINS.glob("vertical-plugins/*/commands"))
    assert not list(PLUGINS.glob("agent-plugins/*/commands"))


def test_assemble_check_is_clean():
    res = subprocess.run(["bash", str(SCRIPTS / "assemble-agentii-namespace.sh"), "--check"],
                         capture_output=True, text=True, cwd=str(KIT))
    assert res.returncode == 0, (res.stdout + res.stderr)[-3000:]
    assert "Assembly complete" in res.stdout


def test_plugin_roots_carry_the_kit():
    roots = [PLUGINS / "agentii-plugin"] + [
        d for d in (PLUGINS / "vertical-plugins").iterdir()
        if (d / ".claude-plugin" / "plugin.json").is_file()]
    assert len(roots) == 14, len(roots)
    for r in roots:
        assert (r / "kit" / "scripts" / "agentii_cmd.py").is_file(), r
        assert (r / "kit" / "contracts" / "kit-root.md").is_file(), r


def test_copy_skills_local_installs_flat_with_wrappers_and_kit(tmp_path):
    target = tmp_path / "ws"
    target.mkdir()
    res = subprocess.run(["bash", str(SCRIPTS / "copy-skills-local.sh"), str(target)],
                         capture_output=True, text=True, cwd=str(KIT))
    assert res.returncode == 0, (res.stdout + res.stderr)[-3000:]
    claude = target / ".claude"
    assert len(sorted((claude / "skills").glob("*/SKILL.md"))) == 85
    assert not (claude / "skills" / "agentii").exists()
    assert (claude / "skills" / "specify" / "SKILL.md").is_file()
    assert (claude / "skills" / ".kit-root").is_file()
    assert len(sorted((claude / "commands" / "agentii").glob("*.md"))) == 86
    assert (claude / "agentii-kit" / "scripts" / "agentii_cmd.py").is_file()
    # SC-033(iii): a clean copy resolves $KIT to the vendored kit without a checkout,
    # and agentii_cmd.py runs.
    probe = subprocess.run(
        ["bash", "-c",
         'd="$PWD"; while [ -z "$KIT" ] && [ "$d" != "/" ]; do '
         '[ -f "$d/.claude/agentii-kit/scripts/agentii_cmd.py" ] && '
         'KIT="$d/.claude/agentii-kit"; d="$(dirname "$d")"; done; printf %s "$KIT"'],
        capture_output=True, text=True, cwd=str(target),
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "empty-home")})
    assert probe.stdout == str(claude / "agentii-kit")
    run = subprocess.run(
        [sys.executable, str(claude / "agentii-kit" / "scripts" / "agentii_cmd.py"), "--help"],
        capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-500:]


def test_constitution_scaffold_has_zero_all_caps_placeholders(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    agentii_cmd.constitution_scaffold(ws)
    text = (ws / "constitution.md").read_text(encoding="utf-8")
    # strip HTML comments + code spans (they may quote the `[ALL_CAPS]` syntax)
    stripped = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    stripped = re.sub(r"`[^`]*`", "", stripped)
    assert re.findall(r"\[[A-Z][A-Z0-9_]*\]", stripped) == []
    assert len(agentii_cmd.core_gate_problems(ws)) == 9  # 5 risk caps + 3 budgets + regime
    assert agentii_cmd.constitution_ratified(ws) is False
