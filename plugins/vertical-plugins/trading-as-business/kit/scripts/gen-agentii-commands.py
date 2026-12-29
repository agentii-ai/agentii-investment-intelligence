#!/usr/bin/env python3
"""gen-agentii-commands.py — generate the 85 `/agentii:<name>` command wrappers.

FR-E08(b) (2026-12-29 Round 8/10; U2/U7/U10): every skill registered in
`skill-registry.yaml` gets a wrapper at `commands/agentii/<name>.md`, and
`copy-skills-local.sh` copies them to `<target>/.claude/commands/agentii/` —
the local-copy channel is the SINGLE `/agentii:*` command surface. The
meta-plugin and the vertical plugins ship no `commands/` (they used to carry
51 + 53 hand-written wrappers that registered `/agentii:*` three to four
times, and 33 of the 85 skills had none at all).

Each wrapper names the FLATTENED skill (`skills/<name>/SKILL.md`) — never a
non-existent namespace ("bundled under models-and-pitches") and never the
wrapper itself ("run agentii:<name>").

The `deck` wrapper is a thin alias for `report` (spec 072 FR-050): it declares
`alias_of: report` and resolves to the same flattened skill.

Usage:
  python3 scripts/gen-agentii-commands.py            # write commands/agentii/*.md
  python3 scripts/gen-agentii-commands.py --check    # verify, exit 1 on drift
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"
REGISTRY = ROOT / "skill-registry.yaml"
OUT_DIR = ROOT / "commands" / "agentii"

# Thin command aliases that are not registry skills (spec 072 FR-050: a MUST).
ALIASES = {
    "deck": {
        "target": "report",
        "description": "Thin alias for the report skill with --format deck (spec 072 FR-050).",
        "body": (
            "Use the Skill tool to run the `report` skill on this workspace with the "
            "deck format (`--format deck`). This is a thin alias, not a second skill: "
            "one implementation, one registry entry, one template set."
        ),
    },
}


def _short_description(desc: object) -> str:
    """A one-line description for the command menu (first sentence, <=160 chars)."""
    s = " ".join(str(desc or "").split())
    m = re.match(r"(.+?\.)\s", s)
    if m and len(m.group(1)) >= 20:
        s = m.group(1)
    if len(s) > 160:
        s = s[:157].rsplit(" ", 1)[0] + "…"
    return s or "agentii skill"


def _yaml_scalar(value: str) -> str:
    """Plain YAML scalar when safe, JSON-quoted otherwise."""
    if value and not re.search(r"[:#\"'`{}\[\]]", value) and not value[0] in "-?!@&*":
        return value
    return json.dumps(value, ensure_ascii=False)


def _skill_descriptions() -> dict[str, str]:
    out: dict[str, str] = {}
    for sk in sorted(PLUGINS.glob("vertical-plugins/*/skills/*/SKILL.md")):
        text = sk.read_text(encoding="utf-8")
        if not text.startswith("---"):
            continue
        try:
            _, fm, _ = text.split("---", 2)
            meta = yaml.safe_load(fm) or {}
        except (ValueError, yaml.YAMLError):
            continue
        out.setdefault(sk.parent.name, _short_description(meta.get("description")))
    return out


def _skill_wrapper(name: str, description: str) -> str:
    return (
        "---\n"
        f"description: {_yaml_scalar(description)}\n"
        "---\n"
        f"Use the Skill tool to run the `{name}` skill on this workspace — the flattened "
        "agentii skill (read its SKILL.md for the full methodology, gates and invocation).\n"
    )


def build() -> dict[str, str]:
    reg = yaml.safe_load(REGISTRY.read_text(encoding="utf-8")) or {}
    names = [e["skill_name"] for e in reg.get("skills", []) if e.get("skill_name")]
    descs = _skill_descriptions()
    out: dict[str, str] = {}
    for name in names:
        out[name] = _skill_wrapper(name, descs.get(name, name))
    for alias, spec in ALIASES.items():
        if alias in out:
            raise SystemExit(f"alias '{alias}' collides with a registry skill")
        out[alias] = (
            "---\n"
            f"description: {_yaml_scalar(spec['description'])}\n"
            f"alias_of: {spec['target']}\n"
            "---\n"
            f"{spec['body']}\n"
        )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="verify only; exit 1 on drift")
    args = ap.parse_args(argv)
    want = build()
    if args.check:
        problems: list[str] = []
        have = {p.stem: p for p in OUT_DIR.glob("*.md")} if OUT_DIR.is_dir() else {}
        for name, text in sorted(want.items()):
            p = have.get(name)
            if p is None:
                problems.append(f"missing: commands/agentii/{name}.md")
            elif p.read_text(encoding="utf-8") != text:
                problems.append(f"stale: commands/agentii/{name}.md")
        for name in sorted(set(have) - set(want)):
            problems.append(f"extra: commands/agentii/{name}.md (not a registry skill or alias)")
        if problems:
            for pr in problems:
                print(pr, file=sys.stderr)
            print(f"FAIL — {len(problems)} wrapper problem(s); run scripts/gen-agentii-commands.py",
                  file=sys.stderr)
            return 1
        print(f"OK — {len(want)} wrappers in commands/agentii/ match skill-registry.yaml")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.md"):
        if old.stem not in want:
            old.unlink()
            print(f"removed commands/agentii/{old.name} (not a registry skill or alias)")
    for name, text in sorted(want.items()):
        (OUT_DIR / f"{name}.md").write_text(text, encoding="utf-8")
    print(f"wrote {len(want)} wrappers to commands/agentii/ "
          f"({len(want) - len(ALIASES)} registry skills + {len(ALIASES)} alias)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
