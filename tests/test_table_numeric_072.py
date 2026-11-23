"""Spec 072 FR-046 — numeric table columns are right-aligned mechanically.

The real-data pilots printed value columns left-aligned because the advisor
warned but no gate enforced the rule. The assembler now marks numeric columns
itself, so the standard cannot depend on the author remembering a class.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import synthesize_report as sr  # noqa: E402


TABLE = """
<table><thead><tr><th>Product</th><th>FY2026</th><th>FY2025</th></tr></thead>
<tbody>
  <tr><td>Mounjaro</td><td>$9,943 million</td><td>4,928</td></tr>
  <tr><td>Zepbound</td><td>$4,928 million</td><td>3,021</td></tr>
  <tr><td>Other</td><td>1,234</td><td>1,100</td></tr>
</tbody></table>
"""


def test_numeric_columns_are_marked_and_text_is_not():
    out = sr._auto_numeric_tables(TABLE)
    assert '<td class="num">$9,943 million</td>' in out
    assert '<td class="num">4,928</td>' in out
    assert '<th class="num">FY2026</th>' in out
    assert '<td>Mounjaro</td>' in out


def test_existing_class_is_preserved():
    table = TABLE.replace('<td>$9,943 million</td>',
                          '<td class="metric">$9,943 million</td>')
    out = sr._auto_numeric_tables(table)
    assert '<td class="metric">$9,943 million</td>' in out
    assert 'class="num"' in out  # the other numeric cells still get it


def test_merged_cells_still_mark_their_numeric_cells():
    table = TABLE.replace('<td>Mounjaro</td>', '<td colspan="2">Mounjaro</td>')
    out = sr._auto_numeric_tables(table)
    assert '<td class="num">$9,943 million</td>' in out
    assert '<td colspan="2">Mounjaro</td>' in out


def test_assemble_marks_numeric_columns(tmp_path):
    import shutil
    import report_v2
    fixture = ROOT / "tests" / "fixtures" / "072" / "thesis"
    thesis = tmp_path / "thesis"
    shutil.copytree(fixture, thesis)
    path, _shash, degraded = report_v2.assemble_v2(thesis)
    assert path.is_file() and not degraded
    html = path.read_text(encoding="utf-8")
    assert 'class="num"' in html


def test_percent_and_negative_values_are_numeric():
    table = ("<table><tr><th>Metric</th><th>Value</th></tr>"
             "<tr><td>Share</td><td>62.57%</td></tr>"
             "<tr><td>Delta</td><td>(1.2)</td></tr></table>")
    out = sr._auto_numeric_tables(table)
    assert '<td class="num">62.57%</td>' in out
    assert '<td class="num">(1.2)</td>' in out
