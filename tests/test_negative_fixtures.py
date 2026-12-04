"""The negative-fixture map names real test files for every blocking gate (T211)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from office import manifest as mf

KIT = Path(__file__).resolve().parents[1]
README = KIT / "tests" / "fixtures" / "office" / "negative" / "README.md"


def test_every_blocking_gate_has_a_named_test():
    text = README.read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| `")]
    named = {re.search(r"`([^`]+)`", line).group(1) for line in rows}
    blocking = set(mf.BLOCKING_GATE_IDS)
    assert blocking <= named, blocking - named
    for line in rows:
        for path in re.findall(r"`tests/([^`]+\.py)`", line):
            assert (KIT / "tests" / path).is_file(), path


def test_chart_negative_fixtures_exist():
    root = KIT / "tests" / "fixtures" / "office" / "negative"
    for name in ("empty-series.xlsx", "constant-series.xlsx", "wrong-orientation.xlsx", "missing-source.xlsx"):
        assert (root / "chart" / name).is_file()
    assert (root / "injection.json").is_file()
