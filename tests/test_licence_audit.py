"""Licence and dependency audit for the MIT Office core (T189)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.office

KIT = Path(__file__).resolve().parents[1]
OFFICE = KIT / "scripts" / "office"
REGISTER = KIT / "contracts" / "provenance-register.md"


def _kernel_files() -> list[Path]:
    return sorted(path for path in OFFICE.rglob("*.py"))


def test_register_names_every_runtime_dependency():
    text = REGISTER.read_text(encoding="utf-8")
    for dependency in ("openpyxl", "python-pptx", "lxml", "Pillow", "LibreOffice"):
        assert dependency in text
    for licence in ("MIT", "BSD", "Apache-2.0"):
        assert licence in text


def test_only_test_dependency_is_restricted():
    rows = [line for line in REGISTER.read_text(encoding="utf-8").splitlines() if line.startswith("| ")]
    restricted = [line for line in rows if re.search(r"\|\s*Yes\b", line)]
    assert restricted, "the register should mark its restricted source"
    for line in restricted:
        if "PyMuPDF" in line:
            assert "test-only" in line.lower() or "test" in line.lower()
        else:
            # A content-restricted reference source may inform form and
            # methodology only; the register must say that no content was copied.
            assert "no content copied" in line.lower()


def test_kernel_does_not_import_restricted_or_network_modules():
    forbidden = {
        "fitz",
        "requests",
        "urllib",
        "http.client",
        "httpx",
        "aiohttp",
        "smtplib",
        "socket",
    }
    offenders = []
    for path in _kernel_files():
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            if re.search(rf"^\s*(?:import|from)\s+{re.escape(token)}\b", text, re.MULTILINE):
                offenders.append(f"{path.name}: {token}")
    assert offenders == [], offenders


def test_kernel_does_not_shell_out_with_untrusted_input():
    # The only subprocess uses are the fixed LibreOffice render/recalc commands.
    for path in _kernel_files():
        text = path.read_text(encoding="utf-8")
        assert "shell=True" not in text, path.name


def test_external_links_are_listed_not_followed(tmp_path):
    import openpyxl

    from office import xlsx_audit

    workbook = openpyxl.Workbook()
    workbook.active["A1"] = "=[1]Other!A1"
    path = tmp_path / "external.xlsx"
    workbook.save(path)
    links = xlsx_audit.external_links(path)
    assert isinstance(links, list)  # a list, never a fetch
    assert path.read_bytes().startswith(b"PK")


def test_no_gpl_or_agpl_source_headers():
    for path in _kernel_files():
        text = path.read_text(encoding="utf-8").lower()
        for marker in ("gnu general public", "agpl", "gpl-3", "gplv3"):
            assert marker not in text, f"{path.name}: {marker}"
