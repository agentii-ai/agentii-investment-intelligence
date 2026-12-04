"""Spec 067 US1 — the nine skills carry the gate call."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "plugins/vertical-plugins/equity-research-core/skills/agentii"

NINE = [
    "business-model", "competitive", "earnings-sentiment", "growth-strategy",
    "recent-quarter", "risk", "secular-trends", "turnaround", "valuation-methods",
]


def test_all_nine_skills_carry_the_gate_call():
    for name in NINE:
        text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
        assert "validation_gate.py" in text, f"{name} has no gate call"
        assert "withheld: true" in text, f"{name} does not say a failing gate withholds"
        assert text.index("validation_gate.py") < text.index("## Memory & Snapshot"), name


def test_the_gate_call_precedes_memory_writes():
    for name in NINE:
        text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
        assert text.index("validation_gate.py") < text.index("`agentii.md`"), name


def test_each_skill_gate_call_red_runs_a_broken_artifact():
    negative = ROOT / "tests/fixtures/067/gate/negative/facts_count_mismatch.md"
    for name in NINE:
        text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
        match = re.search(
            r'python3 "\$KIT/scripts/validation_gate\.py" --artifact <draft-path> --json',
            text,
        )
        assert match, f"{name} has no executable gate call"
        command = match.group(0).replace("<draft-path>", str(negative))
        env = {
            "KIT": str(ROOT),
            "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin:/usr/sbin:/sbin",
        }
        proc = subprocess.run(
            ["/bin/sh", "-c", command],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 1, (name, proc.stdout, proc.stderr)
        result = json.loads(proc.stdout)
        assert result["withheld"] is True, name
        assert any(r["verdict"] == "REFUTED" for r in result["results"]), name


def test_the_gate_call_resolves_the_kit_root():
    for name in NINE:
        text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
        assert "AGENTII_KIT_ROOT" in text, f"{name} does not resolve the kit root"
        assert ".kit-root" in text, f"{name} does not use the installed pointer"
        assert "agentii_cmd.py" in text, f"{name} has no kit sentinel"
        assert '[ -f "$KIT/scripts/validation_gate.py" ]' in text, name
