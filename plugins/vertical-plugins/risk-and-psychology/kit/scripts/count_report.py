#!/usr/bin/env python3
"""Spec 067 FR-012/SC-012 — deterministic count-report formatter/check.

A reported count is either one human sentence carrying its number, population,
n and measurement date, or one atomic machine record carrying the same four
fields. This module never calls a model and never guesses a missing value.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping

REQUIRED = ("number", "population", "n", "measured_at")


def _number_text(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _contains_marker(sentence: str, marker: str) -> bool:
    """Match a number as a token, not as a substring of a larger number."""
    return re.search(rf"(?<![\d.]){re.escape(marker)}(?![\d.])", sentence) is not None


def _missing(payload: Mapping[str, Any], fields: tuple[str, ...] = REQUIRED) -> list[str]:
    problems: list[str] = []
    for field in fields:
        value = payload.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            problems.append(f"missing {field}")
    return problems


def format_count(*, number: Any, population: str, n: int, measured_at: str) -> str:
    """Render the canonical human-readable sentence."""
    return (
        f"{_number_text(number)} {population} (n={n}; measured_at={measured_at})."
    )


def check_count(payload: Mapping[str, Any]) -> list[str]:
    """Return every defect; an empty list means the count is admissible."""
    problems = _missing(payload)
    n = payload.get("n")
    if n is not None and (not isinstance(n, int) or isinstance(n, bool) or n < 0):
        problems.append("n must be a non-negative integer")

    sentence = payload.get("sentence")
    record = payload.get("record")
    if (sentence is None) == (record is None):
        problems.append("exactly one of sentence or record is required")
        return problems

    if sentence is not None:
        if not isinstance(sentence, str) or not sentence.strip():
            problems.append("sentence must be a non-empty string")
        else:
            for field in REQUIRED:
                value = payload.get(field)
                if value is None:
                    continue
                marker = _number_text(value)
                if field == "n":
                    if not _contains_marker(sentence, marker):
                        problems.append(f"sentence does not carry n={marker}")
                elif field == "number":
                    if not _contains_marker(sentence, marker):
                        problems.append(f"sentence does not carry number={marker}")
                elif marker not in sentence:
                    problems.append(f"sentence does not carry {field}={marker}")
    else:
        if not isinstance(record, Mapping) or not record:
            problems.append("record must be a non-empty object")

    return problems


def check_gate_result(result: Mapping[str, Any]) -> list[str]:
    """The gate's machine-readable result is an atomic count record."""
    problems = _missing(result, ("population", "n", "measured_at"))
    n = result.get("n")
    if n is not None and (not isinstance(n, int) or isinstance(n, bool) or n < 0):
        problems.append("n must be a non-negative integer")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Spec 067 count-report formatter/check")
    parser.add_argument("--record", help="JSON file carrying one count record")
    parser.add_argument("--json", action="store_true", help="emit the problems as JSON")
    args = parser.parse_args(argv)
    if not args.record:
        parser.error("--record is required")
    payload = json.loads(Path(args.record).read_text(encoding="utf-8"))
    problems = check_count(payload)
    if args.json:
        print(json.dumps({"ok": not problems, "problems": problems}, indent=2))
    else:
        for problem in problems:
            print(problem)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
