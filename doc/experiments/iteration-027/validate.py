"""Acceptance checks for the isolated F11 graph, without downstream artifacts."""

import argparse
import json
from pathlib import Path

import networkx as nx
from reconstruct import build_network


def fixtures():
    nodes = {
        str(i): [90_000_000 + x, 520_000_000, tags]
        for i, x, tags in [
            (1, 0, {}),
            (2, 1000, {}),
            (3, 1000, {}),
            (4, 2000, {}),
            (5, 3000, {}),
            (6, 4000, {}),
            (7, 5000, {"foot": "no"}),
            (8, 6000, {}),
            (9, 10000, {}),
            (10, 11000, {}),
            (11, 12000, {}),
        ]
    }
    ways = {
        "10": [[1, 2], {"highway": "footway", "bridge": "yes", "layer": "1"}],
        "11": [[3, 4], {"highway": "footway", "tunnel": "yes", "layer": "-1"}],
        "12": [[2, 5, 6], {"highway": "footway", "oneway:foot": "yes"}],
        "13": [[5, 7, 8], {"highway": "footway"}],
        "14": [[5, 6], {"highway": "steps", "covered": "yes", "oneway:foot": "yes"}],
        "15": [[5, 6], {"highway": "steps", "oneway:foot": "yes", "level": "2"}],
        "16": [
            [9, 10, 11],
            {"highway": "footway", "tunnel": "yes", "layer": "-1", "oneway": "yes"},
        ],
        "17": [[10, 8], {"highway": "footway", "tunnel": "yes", "layer": "-1"}],
    }
    graph, _ = build_network(ways, nodes)
    assert not nx.has_path(graph, ("1", "", "1"), ("4", "", "-1"))
    assert nx.has_path(graph, ("1", "", "1"), ("6", "", "0"))
    assert not nx.has_path(graph, ("6", "", "0"), ("5", "", "0"))
    assert not any(state[0] == "7" for state in graph)
    assert graph[("5", "", "0")][("6", "", "0")]["14:0:1"]["shelter"] == "covered"
    assert graph[("5", "", "0")][("6", "", "0")]["12:1:1"]["shelter"] == "outdoor"
    assert not nx.has_path(graph, ("5", "2", "0"), ("6", "", "0"))
    assert nx.has_path(graph, ("11", "", "-1"), ("8", "", "-1"))
    assert nx.has_path(graph, ("8", "", "-1"), ("9", "", "-1"))
    start, end = ("1", "", "1"), ("6", "", "0")
    assert (
        abs(
            nx.dijkstra_path_length(graph, start, end, weight="length")
            - nx.bellman_ford_path_length(graph, start, end, weight="length")
        )
        < 1e-8
    )
    crossing, _ = build_network(
        {"1": [[1, 2], {"highway": "footway"}], "2": [[3, 4], {"highway": "footway"}]},
        {
            "1": [90_000_000, 520_000_000, {}],
            "2": [90_002_000, 520_002_000, {}],
            "3": [90_002_000, 520_000_000, {}],
            "4": [90_000_000, 520_002_000, {}],
        },
    )
    assert nx.number_weakly_connected_components(crossing) == 2


def frozen(artifact):
    nodes = {tuple(row["id"]) for row in artifact["graph"]["nodes"]}
    edges = artifact["graph"]["edges"]
    ways_at_node = {}
    staircase_pairs = set()
    direction_count = 0
    denied_nodes = {
        node
        for kind, node, reason in artifact["decisions"]
        if kind == "node" and reason == "excluded_access"
    }
    assert "4825656515" in denied_nodes
    assert not any(node[0] in denied_nodes for node in nodes)
    for edge in edges:
        start, end = tuple(edge["source"]), tuple(edge["target"])
        assert start in nodes and end in nodes
        if "transfer" in edge:
            assert start[0] == end[0]
            assert start[1] == end[1]
            continue
        way, index, sign = edge["way"], edge["segment"], edge["direction"]
        refs = artifact["source_ways"][way][0]
        pair = tuple(map(str, refs[index : index + 2][::sign]))
        assert (start[0], end[0]) == pair
        assert edge["key"] == f"{way}:{index}:{sign}"
        if way == "778922926":
            assert sign == 1
            direction_count += 1
        if way in {"1553635247", "1553635249"}:
            staircase_pairs.update(pair)
        for state in (start, end):
            if state[0] in {"267283338", "26882835"}:
                ways_at_node.setdefault(state, set()).add(way)
    assert direction_count
    assert {
        "14135124076",
        "14135124077",
        "14135124078",
        "14135124079",
    } <= staircase_pairs
    for node in ("267283338", "26882835"):
        assert any(
            state[0] == node and len(ways) > 1 for state, ways in ways_at_node.items()
        )
    print(
        f"Checked lineage of {len(edges):,} arcs, audited junctions, stairs and access."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path)
    args = parser.parse_args()
    fixtures()
    print("Synthetic F11 structural checks passed.")
    if args.artifact:
        frozen(json.loads(args.artifact.read_bytes()))
