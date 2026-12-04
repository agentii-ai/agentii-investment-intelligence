#!/usr/bin/env python3
"""Spec 067 FR-031/SC-027 — deterministic W3C PROV-O JSON-LD export.

The term table is normative in `contracts/prov-o-mapping.md`. This module is a
small, dependency-free encoder: it records an unmapped edge as an error rather
than inventing a predicate, and it sorts every emitted item so a clean re-export
is byte-identical.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping

TERM_TABLE_VERSION = "1.0.0"
CONTEXT = {
    "prov": "http://www.w3.org/ns/prov#",
    "agentii": "https://agentii.ai/ns/validation#",
}
RELATIONS = {
    "CAUSED": "prov:wasGeneratedBy",
    "INFLUENCED": "prov:wasInfluencedBy",
    "PRECEDENT_FOR": "prov:wasDerivedFrom",
}


class ProvOError(ValueError):
    """An edge type or required graph field cannot be mapped."""


def _node_id(decision_id: str) -> str:
    return decision_id


def _relation_items(edge: Mapping[str, Any]) -> dict[str, Any]:
    edge_type = edge.get("edge_type")
    relation = RELATIONS.get(edge_type)
    if relation is None:
        raise ProvOError(f"unlisted edge_type: {edge_type!r}")
    source = edge.get("source")
    target = edge.get("target")
    if not source or not target:
        raise ProvOError("an edge requires source and target")
    return {
        "@id": _node_id(str(source)),
        relation: {"@id": _node_id(str(target))},
    }


def export_graph(graph: Mapping[str, Any]) -> dict[str, Any]:
    """Map the internal decision graph to PROV-O JSON-LD."""
    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ProvOError("graph requires nodes[] and edges[]")

    items: list[dict[str, Any]] = []
    seen_nodes: set[str] = set()
    for node in nodes:
        if not isinstance(node, Mapping):
            raise ProvOError("every node must be an object")
        decision_id = node.get("decision_id")
        if not isinstance(decision_id, str) or not decision_id:
            raise ProvOError("every node requires decision_id")
        if decision_id in seen_nodes:
            raise ProvOError(f"duplicate decision_id: {decision_id}")
        seen_nodes.add(decision_id)
        item: dict[str, Any] = {
            "@id": decision_id,
            "@type": "prov:Entity",
            "prov:type": node.get("category", "unknown"),
        }
        if node.get("valid_at"):
            item["prov:generatedAtTime"] = node["valid_at"]
        if node.get("recorded_at"):
            item["agentii:recordedAt"] = node["recorded_at"]
        items.append(item)

        used = node.get("used") or node.get("used_activity")
        if isinstance(used, str) and used:
            items.append({"@id": decision_id, "prov:used": {"@id": used}})

    for edge in edges:
        if not isinstance(edge, Mapping):
            raise ProvOError("every edge must be an object")
        items.append(_relation_items(edge))

    run_id = graph.get("run_id")
    if isinstance(run_id, str) and run_id:
        items.append({"@id": f"run:{run_id}", "@type": "prov:Activity"})

    agent = graph.get("agent")
    if isinstance(agent, str) and agent:
        items.append({"@id": f"agent:{agent}", "@type": "prov:Agent"})
        for node in nodes:
            if isinstance(node, Mapping) and node.get("decision_id"):
                items.append({
                    "@id": str(node["decision_id"]),
                    "prov:wasAttributedTo": {"@id": f"agent:{agent}"},
                })

    def sort_key(item: Mapping[str, Any]) -> tuple[str, str, str]:
        relation = next(
            (key for key in item if key.startswith("prov:") and key not in
             {"prov:type", "prov:generatedAtTime", "prov:wasAttributedTo"}),
            "",
        )
        target = item.get(relation, {})
        target_id = target.get("@id", "") if isinstance(target, Mapping) else str(target)
        return (str(item.get("@id", "")), relation, target_id)

    return {
        "@context": CONTEXT,
        "term_table_version": TERM_TABLE_VERSION,
        "@graph": sorted(items, key=sort_key),
    }


def dump_graph(graph: Mapping[str, Any]) -> str:
    """Stable serialization used by tests and the CLI."""
    return json.dumps(
        export_graph(graph),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def trace_path(
    edges: list[dict[str, Any]],
    start: str,
    target: str,
    *,
    max_depth: int = 64,
    edge_types: set[str] | None = None,
) -> list[str] | None:
    """Trace a causal path by edges alone; no transcript or prose is read."""
    if start == target:
        return [start]
    adjacency: dict[str, list[str]] = {}
    for edge in edges:
        if edge_types is not None and edge.get("edge_type") not in edge_types:
            continue
        source = edge.get("source")
        target_id = edge.get("target")
        if isinstance(source, str) and isinstance(target_id, str):
            adjacency.setdefault(source, []).append(target_id)
    queue: list[tuple[str, list[str]]] = [(start, [start])]
    seen = {start}
    while queue:
        node, path = queue.pop(0)
        if len(path) > max_depth:
            continue
        for nxt in adjacency.get(node, []):
            if nxt == target:
                return path + [nxt]
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + [nxt]))
    return None


def export_decision_graph(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    *,
    run_id: str | None = None,
    agent: str | None = None,
) -> dict[str, Any]:
    return export_graph({
        "run_id": run_id,
        "agent": agent,
        "nodes": nodes,
        "edges": edges,
    })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Spec 067 PROV-O JSON-LD export")
    parser.add_argument("--graph", required=True, help="decision graph JSON")
    parser.add_argument("--out", help="write JSON-LD to this path instead of stdout")
    parser.add_argument("--json", action="store_true", help="emit JSON-LD")
    args = parser.parse_args(argv)

    graph = json.loads(Path(args.graph).read_text(encoding="utf-8"))
    try:
        payload = dump_graph(graph)
    except ProvOError as exc:
        print(f"PROV-O ERROR — {exc}", file=sys.stderr)
        return 2
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
