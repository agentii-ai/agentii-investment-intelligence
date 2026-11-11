"""Spec 072 — the deterministic CLI and format selection (T005/T010/T075).

Exit codes are the contract: 0 clean, 1 missing input, 2 gate failure, 3 render
dependency, 4 stale pin, 5 partial success under `both`. `both` must deliver the
passing output and name the blocked one; it must never fail the whole run.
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
import report_cli  # noqa: E402
import report_v2  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "072" / "thesis"


def test_missing_thesis_is_exit_1():
    with pytest.raises(report_cli.CliError) as exc:
        report_cli._thesis("/nonexistent/thesis")
    assert exc.value.code == 1


def test_missing_declaration_is_exit_1(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    (thesis / "report" / "report.json").unlink()
    with pytest.raises(report_cli.CliError) as exc:
        report_cli._declaration(thesis)
    assert exc.value.code == 1
    assert "report.json" in str(exc.value)


def test_unknown_type_lists_the_four_ids(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    (thesis / "report" / "report.json").write_text(
        json.dumps({"report_type": "nope", "format": "report"}), encoding="utf-8")
    with pytest.raises(report_cli.CliError) as exc:
        report_cli._declaration(thesis)
    message = str(exc.value)
    for tid in ("thematic", "tracker", "takeaways", "market_share"):
        assert tid in message


def test_invalid_format_is_exit_1():
    class Args:
        format = "slides"
    with pytest.raises(report_cli.CliError) as exc:
        report_cli._format(Args())
    assert exc.value.code == 1


def test_stale_body_is_exit_4(tmp_path):
    thesis = tmp_path / "thesis"
    shutil.copytree(FIXTURE, thesis)
    with open(thesis / "report" / "body.html", "a", encoding="utf-8") as f:
        f.write("\n<p>late edit</p>\n")
    with pytest.raises(report_cli.CliError) as exc:
        report_cli._validate(thesis, "report")
    assert exc.value.code == 4


def test_validate_report_deck_and_both_are_clean():
    assert report_cli._validate(FIXTURE, "report") == 0
    assert report_cli._validate(FIXTURE, "deck") == 0
    assert report_cli._validate(FIXTURE, "both") == 0


def test_assemble_both_delivers_each_output():
    assert report_cli._assemble(FIXTURE, "both", None) == 0
    assert (FIXTURE / "thesis-report.html").is_file()
    assert (FIXTURE / "deck-report.html").is_file()


def test_partial_both_is_exit_5_when_the_deck_is_blocked(monkeypatch):
    def blocked(thesis):
        raise check_deck.DeckError("deck gate failed:\n- label title")
    monkeypatch.setattr(check_deck, "assemble_deck", blocked)
    with pytest.raises(report_cli.CliError) as exc:
        report_cli._assemble(FIXTURE, "both", None)
    assert exc.value.code == 5
    assert "deck" in str(exc.value)


def test_partial_both_is_exit_5_when_the_report_is_blocked(monkeypatch):
    def blocked(thesis, out_path=None, **kw):
        raise ValueError("report gate failed:\n- a problem")
    monkeypatch.setattr(report_v2, "assemble_v2", blocked)
    with pytest.raises(report_cli.CliError) as exc:
        report_cli._assemble(FIXTURE, "both", None)
    assert exc.value.code == 5
    assert "report" in str(exc.value)


def test_all_blocked_both_is_exit_2(monkeypatch):
    def blocked_report(thesis, out_path=None, **kw):
        raise ValueError("report gate failed")

    def blocked_deck(thesis):
        raise check_deck.DeckError("deck gate failed")
    monkeypatch.setattr(report_v2, "assemble_v2", blocked_report)
    monkeypatch.setattr(check_deck, "assemble_deck", blocked_deck)
    with pytest.raises(report_cli.CliError) as exc:
        report_cli._assemble(FIXTURE, "both", None)
    assert exc.value.code == 2
