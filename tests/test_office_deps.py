"""Dependency probe behaviour (FR-130–FR-135)."""
from __future__ import annotations

import pytest

from office import deps
from office.paths import DependencyError

pytestmark = pytest.mark.office


class _Spec:
    def __init__(self, present: bool):
        self._present = present

    def __bool__(self):
        return False


def _fake_find_spec(missing: set[str]):
    def find_spec(name):
        return None if name in missing else _Spec(True)

    return find_spec


def test_all_present(monkeypatch):
    monkeypatch.setattr(deps.importlib.util, "find_spec", _fake_find_spec(set()))
    monkeypatch.setattr(
        deps.shutil,
        "which",
        lambda name: f"/opt/homebrew/bin/{name}" if name in {"soffice", "pdftoppm"} else None,
    )
    monkeypatch.setattr(deps, "_font_list", lambda: "Arial\nGeorgia\nCourier New\n")
    report = deps.probe()
    assert report["ok"] is True
    assert report["missing"] == []
    assert report["libreoffice"].endswith("soffice")
    assert report["missing_fonts"] == []


def test_missing_library_reports_remediation(monkeypatch):
    monkeypatch.setattr(deps.importlib.util, "find_spec", _fake_find_spec({"openpyxl"}))
    monkeypatch.setattr(deps.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(deps, "_font_list", lambda: "Arial\nGeorgia\nCourier New\n")
    report = deps.probe()
    assert report["ok"] is False
    assert "openpyxl" in report["missing"]
    assert any("pip install openpyxl" in item for item in report["remediation"])


def test_missing_soffice(monkeypatch):
    monkeypatch.setattr(deps.importlib.util, "find_spec", _fake_find_spec(set()))
    monkeypatch.setattr(deps, "_find_soffice", lambda: "")
    monkeypatch.setattr(deps.shutil, "which", lambda name: "/usr/bin/pdftoppm")
    monkeypatch.setattr(deps, "_font_list", lambda: "Arial")
    report = deps.probe()
    assert report["ok"] is False
    assert "soffice" in report["missing"]
    assert any("LibreOffice" in item for item in report["remediation"])


def test_missing_font_is_declared(monkeypatch):
    monkeypatch.setattr(deps.importlib.util, "find_spec", _fake_find_spec(set()))
    monkeypatch.setattr(deps.shutil, "which", lambda name: "/usr/bin/soffice")
    monkeypatch.setattr(deps, "_font_list", lambda: "Arial\nCourier New\n")
    report = deps.probe()
    assert report["fonts"]["Georgia"] is False
    assert "Georgia" in report["missing_fonts"]
    assert any("Georgia" in item for item in report["remediation"])


def test_probe_reports_libraries_and_renderer_versions(monkeypatch):
    monkeypatch.setattr(deps.importlib.util, "find_spec", _fake_find_spec(set()))
    monkeypatch.setattr(
        deps.shutil,
        "which",
        lambda name: f"/opt/homebrew/bin/{name}" if name in {"soffice", "pdftoppm"} else None,
    )
    monkeypatch.setattr(deps, "_font_list", lambda: "Arial\nGeorgia\nCourier New\n")
    monkeypatch.setattr(deps, "_soffice_version", lambda path: "LibreOffice 26.8.0.2")
    report = deps.probe()
    assert report["versions"]["openpyxl"]
    assert report["versions"]["python-pptx"]
    assert report["renderer"] == "LibreOffice 26.8.0.2"
    assert report["python"]


def test_require_raises_typed_error(monkeypatch):
    monkeypatch.setattr(deps.importlib.util, "find_spec", _fake_find_spec({"pptx"}))
    with pytest.raises(DependencyError) as excinfo:
        deps.require("pptx", "python-pptx")
    assert excinfo.value.exit_code == 2
    assert "python-pptx" in str(excinfo.value)
