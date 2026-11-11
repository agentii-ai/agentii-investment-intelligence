"""Spec 072 T013/T052 — converge pins for the v2 artifacts.

A body edit after front matter is `stale-front-matter` (exit 4); a front-matter
or slide-plan edit after assembly is a stale pin finding. Converge is the only
reader that can compare the delivered file to the disk, so these cases are
proven on real assembled artifacts.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_deck  # noqa: E402
import converge  # noqa: E402
import report_v2  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"


@pytest.fixture()
def assembled(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    report_v2.assemble_v2(thesis)
    check_deck.assemble_deck(thesis)
    return thesis


def test_clean_assembled_thesis_converges(assembled):
    assert converge.run(assembled, {})["status"] == "converged"


def test_body_edit_after_front_matter_is_stale_front_matter(assembled):
    with open(assembled / "report" / "body.html", "a", encoding="utf-8") as f:
        f.write("\n<p>late edit</p>\n")
    result = converge.run(assembled, {})
    assert result["status"] == "stale-front-matter"
    assert (assembled / "tasks.md").read_text(encoding="utf-8").count(
        "stale-front-matter") >= 1


def test_front_matter_edit_after_assembly_is_a_pin_finding(assembled):
    fm = assembled / "report" / "front-matter.json"
    doc = json.loads(fm.read_text(encoding="utf-8"))
    doc["whats_changed"] = ["one line"]
    fm.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                  encoding="utf-8")
    result = converge.run(assembled, {})
    assert result["status"] == "stale-pin"
    assert "front-matter.json changed" in (
        assembled / "tasks.md").read_text(encoding="utf-8")


def test_slide_plan_edit_after_assembly_is_a_pin_finding(assembled):
    plan = assembled / "deck" / "slide-plan.yaml"
    plan.write_text(plan.read_text(encoding="utf-8") + "\n# edited\n",
                    encoding="utf-8")
    result = converge.run(assembled, {})
    assert result["status"] == "stale-pin"
    assert "slide plan changed" in (assembled / "tasks.md").read_text(
        encoding="utf-8")
