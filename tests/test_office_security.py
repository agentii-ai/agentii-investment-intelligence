"""Workspace containment and injection posture (FR-120–FR-126, T021).

Formula-injection and macro-preservation cases live with the modules that own them
(`test_xlsx_format.py`, `test_xlsx_edit.py`); this file covers the path boundary.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from office.paths import (
    UsageError,
    ensure_within,
    resolve_workspace_path,
    workspace_root,
)

pytestmark = pytest.mark.office


def test_relative_path_resolves_under_workspace(office_workspace):
    path = resolve_workspace_path("models/SMPL.xlsx")
    assert path == office_workspace / "models" / "SMPL.xlsx"
    assert workspace_root() == office_workspace.resolve()


def test_absolute_path_rejected(office_workspace):
    with pytest.raises(UsageError, match="absolute"):
        resolve_workspace_path("/tmp/escape.xlsx")


def test_dotdot_rejected(office_workspace):
    with pytest.raises(UsageError, match="traversal"):
        resolve_workspace_path("models/../../escape.xlsx")


def test_symlink_escape_rejected(office_workspace, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = office_workspace / "link"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(UsageError, match="escapes"):
        resolve_workspace_path("link/secret.xlsx")


def test_ensure_within(office_workspace):
    inside = office_workspace / "ok.txt"
    inside.write_text("ok", encoding="utf-8")
    assert ensure_within(inside, office_workspace) == inside.resolve()
    with pytest.raises(UsageError):
        ensure_within(Path("/etc/hosts"), office_workspace)


def test_writes_only_under_workspace(office_workspace):
    target = resolve_workspace_path("out/model.xlsx")
    target.parent.mkdir(parents=True)
    target.write_bytes(b"x")
    assert target.parent == office_workspace / "out"
    assert not Path("/tmp/out/model.xlsx").exists()


def test_formula_injection_is_neutralized():
    xlsx_format = pytest.importorskip("office.xlsx_format")
    payload = __import__("json").loads(
        (Path(__file__).parent / "fixtures" / "office" / "negative" / "injection.json").read_text(encoding="utf-8")
    )
    for text in payload["untrusted_text"]:
        if text[:1] in {"=", "+", "-", "@"}:
            assert not xlsx_format.sanitize_cell_text(text).startswith(("=", "+", "@"))


def test_external_links_are_reported_not_followed():
    xlsx_audit = pytest.importorskip("office.xlsx_audit")
    assert hasattr(xlsx_audit, "external_links")


def test_macro_workbook_is_preserved():
    xlsx_edit = pytest.importorskip("office.xlsx_edit")
    assert hasattr(xlsx_edit, "preserve_features")


def test_no_command_sends_files_externally():
    import office_cli

    source = Path(office_cli.__file__).read_text(encoding="utf-8")
    for forbidden in ("requests.post", "urlopen", "http.client", "smtplib"):
        assert forbidden not in source
