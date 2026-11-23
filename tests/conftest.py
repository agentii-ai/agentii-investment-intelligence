"""Spec 039 pytest configuration and shared fixtures.

- Adds `--run-live` opt-in flag; `live`-marked tests are skipped unless it is passed.
- Provides fixture-loading helpers for the key-free, deterministic data-tools suite.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

# Spec 073: `scripts/` holds the `office` package and `office_cli.py`.
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def pytest_addoption(parser):
    parser.addoption(
        "--run-live",
        action="store_true",
        default=False,
        help="Run @pytest.mark.live tests against real external endpoints (needs API-key secrets).",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-live"):
        return
    skip_live = pytest.mark.skip(reason="live test: pass --run-live (and set API-key secrets) to run")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture
def load_fixture():
    """Return a loader for recorded JSON fixtures under tests/fixtures/.

    Usage: `data = load_fixture("tools/fred_gdp.json")`.
    """

    def _load(rel_path: str):
        path = FIXTURES_DIR / rel_path
        return json.loads(path.read_text(encoding="utf-8"))

    return _load


# --- Spec 073 Office kernel fixtures ---------------------------------------

OFFICE_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "office"


@pytest.fixture
def office_fixtures_dir() -> Path:
    return OFFICE_FIXTURES


@pytest.fixture
def office_workspace(tmp_path, monkeypatch):
    """Isolate AGENTII_WORKSPACE_ROOT and AGENTII_BENCHMARK_ROOT per test."""
    root = tmp_path / "workspace"
    root.mkdir()
    monkeypatch.setenv("AGENTII_WORKSPACE_ROOT", str(root))
    bench = tmp_path / "benchmark"
    bench.mkdir()
    monkeypatch.setenv("AGENTII_BENCHMARK_ROOT", str(bench))
    return root


@pytest.fixture
def sample_workbook_spec():
    """Minimal schema-valid workbook spec (3-statement, one year of history)."""
    return {
        "spec_version": "2.0",
        "model_kind": "3-statement",
        "title": "Sample Co — Three Statement Model",
        "primary_ticker": "SMPL",
        "as_of_date": "2026-06-30",
        "as_of_cutoff": "2026-06-30",
        "currency": "USD",
        "units": "usd_millions",
        "template": {"id": "house-3statement", "version": "1.0.0"},
        "sheets": [
            {
                "name": "Cover",
                "role": "cover",
                "rows": [{"label": "Sample Co", "kind": "header"}],
            },
            {
                "name": "Inputs",
                "role": "inputs",
                "rows": [
                    {"label": "Revenue FY2025", "kind": "item"},
                    {"label": "Growth FY2026E", "kind": "item"},
                ],
            },
            {
                "name": "Model",
                "role": "statement",
                "rows": [
                    {"label": "Revenue FY2025", "kind": "item"},
                    {"label": "Revenue FY2026E", "kind": "item"},
                    {"label": "Gross profit FY2026E", "kind": "subtotal"},
                ],
            },
            {
                "name": "Checks",
                "role": "checks",
                "rows": [{"label": "Balance sheet ties", "kind": "item"}],
            },
            {
                "name": "Sources",
                "role": "sources",
                "rows": [{"label": "FY2025 10-K", "kind": "item"}],
            },
            {
                "name": "Audit",
                "role": "audit",
                "rows": [{"label": "Audit log", "kind": "item"}],
            },
        ],
        "named_ranges": {
            "Revenue_FY2025": "Inputs!$B$2",
            "Growth_FY2026E": "Inputs!$B$3",
        },
        "input_cells": [
            {
                "cell_ref": "Inputs!$B$2",
                "label": "Revenue FY2025",
                "value": 500.0,
                "classification": "historical",
                "origin": "extraction",
                "source_id": "src-10k-2025",
                "verification": {
                    "source": "SMPL 10-K FY2025",
                    "page_or_cell": "p.42",
                    "extractor": "pipeline:sec-xbrl",
                    "verified_at": "2026-06-28T10:00:00Z",
                },
            },
            {
                "cell_ref": "Inputs!$B$3",
                "label": "Growth FY2026E",
                "value": 0.08,
                "classification": "assumption",
                "origin": "assumption",
                "rationale": "Analyst base case; management guidance midpoint",
            },
        ],
        "formula_cells": [
            {
                "cell_ref": "Model!$B$2",
                "formula": "=Inputs!$B$2",
                "category": "projection",
            },
            {
                "cell_ref": "Model!$B$3",
                "formula": "=Inputs!$B$2*(1+Inputs!$B$3)",
                "category": "projection",
            },
            {
                "cell_ref": "Model!$B$4",
                "formula": "=Model!$B$3*0.4",
                "category": "margin",
            },
        ],
        "checks": [
            {
                "id": "chk-bs",
                "label": "Balance sheet ties",
                "formula": "=ABS(Model!$B$3-Model!$B$3)<0.001",
                "severity": "critical",
            }
        ],
        "formatting": {
            "currency_format": "#,##0.0",
            "percent_format": "0.0%",
            "multiple_format": "0.0x",
            "zero_format": "0.0",
            "negative_style": "parentheses",
            "font": "Arial",
            "colors": {
                "input": "#0000FF",
                "formula": "#000000",
                "cross_sheet": "#008000",
                "external": "#FF0000",
                "warning": "#FFC000",
            },
        },
        "source_register": [
            {
                "id": "src-10k-2025",
                "source": "SMPL 10-K FY2025",
                "citation_url": "https://example.com/smpl-10k",
                "as_of": "2025-12-31",
                "publication_date": "2026-02-20",
                "classification": "filing",
            }
        ],
        "companion_summary": {
            "path": "SMPL-3statement-summary.md",
            "required_sections": [
                "what_was_built",
                "checks_run",
                "assumptions",
                "source_coverage",
                "unresolved_warnings",
                "file_paths",
            ],
        },
        "audit_attestation": {"required": True, "rules_version": "1.0"},
        "construction_notes": [
            {
                "schedule": "Revenue build",
                "method": "Prior-year revenue grown at the assumption rate",
                "rationale": "Single driver keeps the model auditable",
            }
        ],
        "construction_notes_status": "supplied",
    }


@pytest.fixture
def sample_deck_spec():
    """Minimal schema-valid two-slide deck spec (title + content)."""
    return {
        "spec_version": "2.0",
        "deck_type": "pitch-deck",
        "title": "Sample Co — Investment Case",
        "primary_ticker": "SMPL",
        "as_of_date": "2026-06-30",
        "design_tokens": {"mode": "default", "version": "1.2.0"},
        "sections": [
            {"id": "sec-case", "title": "Investment case"},
        ],
        "slides": [
            {
                "id": "s1",
                "kind": "title",
                "title": "Sample Co — Investment Case",
                "subtitle": "Project Lightyear | June 2026",
                "footer_source": "Company filings; Agentii analysis",
            },
            {
                "id": "s2",
                "kind": "content",
                "section_id": "sec-case",
                "action_title": "Revenue grows 8% with steady 40% gross margin",
                "body": [
                    {"type": "bullets", "items": ["Base case grows 8%", "Margin holds at 40%"]}
                ],
                "trace_refs": [
                    {"figure_id": "rev26", "model_ref": "Model!B3"},
                ],
                "footer_source": "Source: SMPL 10-K FY2025; Agentii model",
                "notes": {
                    "trace_refs": [
                        {"figure_id": "rev26", "model_ref": "Model!B3"},
                    ]
                },
            },
        ],
        "company": {"name": "Sample Co", "sector": "Industrials"},
    }
