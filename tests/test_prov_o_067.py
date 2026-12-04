"""Spec 067 FR-031/SC-027 — deterministic W3C PROV-O export."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
GRAPH = ROOT / "tests/fixtures/067/decision/graph.json"

from prov_o import ProvOError, dump_graph, export_graph, trace_path  # noqa: E402


def _graph() -> dict:
    return json.loads(GRAPH.read_text(encoding="utf-8"))


def _items(export: dict) -> list[dict]:
    return export["@graph"]


def test_every_node_is_entity_and_every_edge_has_its_relation():
    export = export_graph(_graph())
    ids = [item.get("@id") for item in _items(export)]
    assert "dec_AAAAAAAAAAAAAAAAAAAAAAAAAA" in ids
    assert "dec_BBBBBBBBBBBBBBBBBBBBBBBBBB" in ids
    assert "dec_CCCCCCCCCCCCCCCCCCCCCCCCCC" in ids
    assert any(item.get("@id") == "run:run-1" and item.get("@type") == "prov:Activity"
               for item in _items(export))
    assert any(item.get("prov:wasGeneratedBy", {}).get("@id") ==
               "dec_BBBBBBBBBBBBBBBBBBBBBBBBBB" for item in _items(export))
    assert any(item.get("prov:wasInfluencedBy", {}).get("@id") ==
               "dec_CCCCCCCCCCCCCCCCCCCCCCCCCC" for item in _items(export))
    assert any(item.get("prov:wasDerivedFrom", {}).get("@id") ==
               "dec_CCCCCCCCCCCCCCCCCCCCCCCCCC" for item in _items(export))


def test_agent_is_typed_and_attributed():
    export = export_graph(_graph())
    assert any(item.get("@id") == "agent:skill:recent-quarter"
               and item.get("@type") == "prov:Agent" for item in _items(export))


def test_clean_reexport_is_byte_identical():
    one = dump_graph(_graph())
    two = dump_graph(_graph())
    assert one == two


def test_trace_by_edges_alone():
    path = trace_path(
        _graph()["edges"],
        "dec_AAAAAAAAAAAAAAAAAAAAAAAAAA",
        "dec_CCCCCCCCCCCCCCCCCCCCCCCCCC",
        edge_types={"CAUSED", "INFLUENCED"},
    )
    assert path == [
        "dec_AAAAAAAAAAAAAAAAAAAAAAAAAA",
        "dec_BBBBBBBBBBBBBBBBBBBBBBBBBB",
        "dec_CCCCCCCCCCCCCCCCCCCCCCCCCC",
    ]


def test_unlisted_edge_is_rejected_before_export():
    graph = _graph()
    graph["edges"][0]["edge_type"] = "MAYBE"
    with pytest.raises(ProvOError):
        export_graph(graph)
