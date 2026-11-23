"""CLI surface: --json, exit codes and missing-argument failures (FR-120–FR-126)."""
from __future__ import annotations

import json

import pytest

import office_cli

pytestmark = pytest.mark.office


def test_deps_json(capsys):
    code = office_cli.main(["deps", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert "ok" in payload and "missing" in payload and "remediation" in payload
    assert code in {0, 2}


def test_manifest_verify_missing_path_is_usage_error(office_workspace, capsys):
    code = office_cli.main(["manifest", "verify", "--path", "missing.xlsx", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["status"] == "usage"


def test_absolute_path_is_rejected(office_workspace, capsys):
    code = office_cli.main(["manifest", "verify", "--path", "/etc/passwd", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert "absolute" in payload["error"]


def test_path_traversal_is_rejected(office_workspace, capsys):
    code = office_cli.main(["read-xlsx", "--path", "../secret.xlsx", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert "traversal" in payload["error"]


def test_missing_argument_exits_2(capsys):
    with pytest.raises(SystemExit) as excinfo:
        office_cli.main(["build-xlsx", "--out", "x.xlsx"])
    assert excinfo.value.code == 2


def test_unknown_command_exits_2(capsys):
    with pytest.raises(SystemExit) as excinfo:
        office_cli.main(["nonsense"])
    assert excinfo.value.code == 2


def test_route_editable_office():
    assert office_cli.route_request("build an editable xlsx model") == {
        "route": "073",
        "formats": ["xlsx"],
        "confirm": False,
    }


def test_route_pdf():
    assert office_cli.route_request("produce a PDF research report")["route"] == "072"


def test_route_ambiguous_requires_confirmation():
    result = office_cli.route_request("make me a report and deck")
    assert result["confirm"] is True


def test_route_bare_deck_requires_confirmation():
    result = office_cli.route_request("create a deck")
    assert result["confirm"] is True
    assert result["route"] is None


def test_route_editable_deck_is_073():
    result = office_cli.route_request("create an editable deck")
    assert result == {"route": "073", "formats": ["pptx"], "confirm": False}


def test_route_pdf_deck_is_072():
    result = office_cli.route_request("create a PDF deck")
    assert result == {"route": "072", "formats": ["pdf"], "confirm": False}
