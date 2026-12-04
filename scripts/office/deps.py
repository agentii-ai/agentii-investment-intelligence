"""Dependency probe for the Office kernel (spec 073 FR-130–FR-135)."""
from __future__ import annotations

import importlib.metadata
import importlib.util
import platform
import shutil
import subprocess
from pathlib import Path

MODULES = {
    "openpyxl": "openpyxl",
    "python-pptx": "pptx",
    "lxml": "lxml",
    "PyYAML": "yaml",
    "jsonschema": "jsonschema",
    "Pillow": "PIL",
    "PyMuPDF": "fitz",
}

FONT_FAMILIES = ("Arial", "Georgia", "Courier New")


def _font_list() -> str:
    fc_list = shutil.which("fc-list")
    if not fc_list:
        return ""
    try:
        return subprocess.run(
            [fc_list, ":", "family"], capture_output=True, text=True, timeout=20
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _find_soffice() -> str:
    soffice = shutil.which("soffice") or ""
    if soffice:
        return soffice
    for candidate in (
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        "/opt/libreoffice/program/soffice",
    ):
        if Path(candidate).is_file():
            return candidate
    return ""


def _soffice_version(soffice: str) -> str:
    if not soffice:
        return "unavailable"
    try:
        result = subprocess.run(
            [soffice, "--version"], capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    first_line = (result.stdout or result.stderr or "").strip().splitlines()
    return first_line[0] if first_line else "unknown"


def version_report(soffice: str = "") -> dict:
    """Library, Python and renderer versions for reproducible build records."""
    if not soffice:
        soffice = _find_soffice()
    versions: dict[str, str] = {}
    for label in MODULES:
        try:
            versions[label] = importlib.metadata.version(label)
        except importlib.metadata.PackageNotFoundError:
            versions[label] = "missing"
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "versions": versions,
        "renderer": _soffice_version(soffice),
    }


def probe() -> dict:
    """Return a machine-readable dependency report."""
    missing: list[str] = []
    remediation: list[str] = []
    for label, module in MODULES.items():
        if importlib.util.find_spec(module) is None:
            missing.append(label)
            remediation.append(f"pip install {label}")
    soffice = _find_soffice()
    if not soffice:
        missing.append("soffice")
        remediation.append("install LibreOffice (brew install --cask libreoffice)")
    pdftoppm = shutil.which("pdftoppm") or ""
    if not pdftoppm:
        missing.append("pdftoppm")
        remediation.append("install poppler (brew install poppler)")
    fonts = _font_list()
    missing_fonts = [f for f in FONT_FAMILIES if fonts and f.lower() not in fonts.lower()]
    if fonts:
        for font in missing_fonts:
            remediation.append(f"install font: {font}")
    return {
        "ok": not missing,
        "missing": missing,
        "remediation": remediation,
        "libreoffice": soffice,
        "pdftoppm": pdftoppm,
        "fonts": {f: (not fonts or f.lower() in fonts.lower()) for f in FONT_FAMILIES},
        "missing_fonts": missing_fonts,
        **version_report(soffice),
    }


def require(module: str, label: str | None = None) -> None:
    from .paths import DependencyError

    if importlib.util.find_spec(module) is None:
        name = label or module
        raise DependencyError(f"missing dependency: {name}; install with `pip install {name}`")
