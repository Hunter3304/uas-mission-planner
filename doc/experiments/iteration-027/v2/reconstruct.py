"""Build the second experimental graph as a controlled change to verified v1 arcs."""

import argparse
import json
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from itertools import product
from pathlib import Path

import networkx as nx
from uas_planner.core.geodata import checksum, safe_file

V1_SHA = "15a8b1e89d68b89f423a785a0cdc5b6d54d8259446738ce2a4ebb0e934ae243d"
POLICY = "f11-public-pedestrian-v2"
PEDESTRIAN = {"footway", "path", "pedestrian"}
OFF = {None, "", "no", "false", "0"}


def floors(value):
    """Distinguish absent or invalid levels from a set of explicit floors."""
    if not value:
        return None
    try:
        values = frozenset(Decimal(token.strip()) for token in value.split(";"))
    except InvalidOperation:
        return None
    return values if all(number.is_finite() for number in values) else None


def landing(node, refs, tags, levels):
    if levels is None or len(levels) != 2 or tags.get("highway") != "steps":
        return None
    if refs[0] == refs[-1] or max(levels) - min(levels) != 1:
        return None
    incline = tags.get("incline")
    if incline not in {"up", "down"} or int(node) not in (refs[0], refs[-1]):
        return None
    upper = (int(node) == refs[-1]) == (incline == "up")
    return max(levels) if upper else min(levels)


def decision(left, right, ways, portals):
    node, a_floor, a_layer = left[:3]
    b_floor, b_layer = right[1:3]
    a_refs, a_tags = ways[left[3]]
    b_refs, b_tags = ways[right[3]]
    if left[:3] == right[:3]:
        return "retained_v1_state"
    if (left[:3], right[:3]) in portals:
        return "retained_v1_portal"
    if a_layer != b_layer:
        return "review_different_layer"
    a, b = floors(a_floor), floors(b_floor)
    if a is not None and b is not None:
        if a == b:
            return "equivalent_floor_tokens"
        if not a & b:
            return "blocked_incompatible_floors"
        for refs, tags, values, approach in (
            (a_refs, a_tags, a, b),
            (b_refs, b_tags, b, a),
        ):
            floor = landing(node, refs, tags, values)
            if floor is not None and approach == {floor}:
                return "incline_supported_stair_landing"
        return "review_multilevel"
    if {a_floor, b_floor} != {"", "0"}:
        return "review_unknown_floor"
    at_end = int(node) in (a_refs[0], a_refs[-1], b_refs[0], b_refs[-1])
    if not at_end:
        return "review_unknown_floor_interior"
    if a_tags.get("tunnel") == b_tags.get("tunnel") == "building_passage":
        return "shared_building_passage_ground_approach"
    if (
        a_layer == "0"
        and all(tags.get("highway") in PEDESTRIAN for tags in (a_tags, b_tags))
        and all(
            tags.get(key) in OFF
            for tags in (a_tags, b_tags)
            for key in ("bridge", "tunnel", "indoor", "incline", "ramp")
        )
    ):
        return "shared_outdoor_ground_approach"
    return "review_unknown_floor_context"


def build(v1):
    """Keep physical arcs intact and insert only explicit way-to-way movements."""
    nodes = {tuple(row["id"]): row for row in v1["graph"]["nodes"]}
    by_node = Counter(state[0] for state in nodes)
    split = {node for node, count in by_node.items() if count > 1}
    ways = v1["source_ways"]
    graph = nx.MultiDiGraph()
    incoming, outgoing = defaultdict(set), defaultdict(set)
    portals = set()
    for edge in v1["graph"]["edges"]:
        a, b = tuple(edge["source"]), tuple(edge["target"])
        if "transfer" in edge:
            portals.add((a, b))
            continue
        way = edge["way"]
        u = (*a, way, "out") if a[0] in split else a
        v = (*b, way, "in") if b[0] in split else b
        if a[0] in split:
            outgoing[a[0]].add(u)
        if b[0] in split:
            incoming[b[0]].add(v)
        for key, state in ((u, a), (v, b)):
            if key not in graph:
                graph.add_node(key, x=nodes[state]["x"], y=nodes[state]["y"])
        attrs = {
            key: value
            for key, value in edge.items()
            if key not in {"key", "source", "target"}
        }
        graph.add_edge(u, v, key=edge["key"], **attrs)

    ledger = []
    for node in sorted(split, key=int):
        for a, b in product(sorted(incoming[node]), sorted(outgoing[node])):
            reason = decision(a, b, ways, portals)
            allowed = not reason.startswith(("review_", "blocked_"))
            ledger.append((a, b, reason, allowed))
            if allowed:
                # An arrival can select an outgoing way, but cannot cascade through another
                # movement without first traversing a physical arc.
                graph.add_edge(a, b, key="movement", length=0.0, transfer=reason)
    return graph, ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v1", type=Path, required=True)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if checksum(args.v1) != V1_SHA:
        raise ValueError("Unexpected v1 comparison artifact")
    v1 = json.loads(args.v1.read_bytes())
    original = v1["manifest"]
    study = args.study / "study.json"
    manifest = json.loads(study.read_bytes())
    (pbf,) = (name for name in manifest["osm_raw_paths"] if name.endswith(".pbf"))
    for name, path in (
        ("study", study),
        ("pbf", safe_file(args.study, pbf)),
        ("gpkg", safe_file(args.study, "osm/features.gpkg")),
    ):
        if checksum(path) != original[f"{name}_sha256"]:
            raise ValueError(f"Frozen {name} differs from the v1 source")
    graph, ledger = build(v1)
    counts = {
        "states": len(graph),
        "physical_arcs": sum("way" in data for _, _, data in graph.edges(data=True)),
        "transfer_arcs": sum(
            "transfer" in data for _, _, data in graph.edges(data=True)
        ),
        "weak_components": nx.number_weakly_connected_components(graph),
        "strong_components": nx.number_strongly_connected_components(graph),
        "largest_weak_component": max(map(len, nx.weakly_connected_components(graph))),
        "movements": dict(
            sorted(Counter(reason for _, _, reason, _ in ledger).items())
        ),
    }
    artifact = {
        "manifest": {
            **original,
            "schema_version": 2,
            "policy": POLICY,
            "counts": counts,
            "v1_sha256": V1_SHA,
            "builder_sha256": checksum(Path(__file__)),
        },
        "graph": nx.node_link_data(graph, edges="edges"),
        "movements": ledger,
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(
            artifact, stream, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        stream.write("\n")
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
