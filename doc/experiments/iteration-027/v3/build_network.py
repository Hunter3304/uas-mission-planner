"""Build the isolated v3 graph with per-approach stair landing checks."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

import networkx as nx
from uas_planner.core.geodata import checksum, safe_file

V2_SCRIPTS = Path(__file__).resolve().parents[1] / "v2"
sys.path.insert(0, str(V2_SCRIPTS))
import reconstruct as v2

V2_SHA = "7d32f168915ec951def52fe4195f32486b03d123a4904b30c07f8d9676254f28"
POLICY = "f11-public-pedestrian-v3"


def vertical_way(tags):
    raw = tags.get("level", "")
    return ";" in raw and (tags.get("highway") == "steps" or tags.get("ramp") == "yes")


def endpoint_floor(node, refs, tags, node_tags):
    """Infer a landing only at an endpoint, with consistent source evidence."""
    values = v2.floors(tags.get("level"))
    if not values or refs[0] == refs[-1] or int(node) not in (refs[0], refs[-1]):
        return None
    explicit = v2.floors(node_tags.get("level"))
    inferred = None
    incline = tags.get("incline")
    if (
        len(values) == 2
        and max(values) - min(values) == 1
        and incline in {"up", "down"}
    ):
        upper = (int(node) == refs[-1]) == (incline == "up")
        inferred = max(values) if upper else min(values)
    if node_tags.get("level") is not None:
        if not explicit or len(explicit) != 1 or not explicit <= values:
            return None
        floor = next(iter(explicit))
        return floor if inferred is None or inferred == floor else None
    return inferred


def approach_floor(state, ways, nodes):
    node, raw, _, way = state[:4]
    refs, tags = ways[way]
    if vertical_way(tags):
        return endpoint_floor(node, refs, tags, nodes[node][2])
    values = v2.floors(raw)
    # An explicit level on the common node may locate a multi-floor approach.
    tag = nodes[node][2].get("level")
    if tag is not None:
        explicit = v2.floors(tag)
        if (
            not explicit
            or len(explicit) != 1
            or (values is not None and not explicit <= values)
        ):
            return None
        return next(iter(explicit))
    return next(iter(values)) if values and len(values) == 1 else None


def movement(left, right, ways, nodes, portals):
    a_way, b_way = left[3], right[3]
    vertical = vertical_way(ways[a_way][1]), vertical_way(ways[b_way][1])
    if a_way == b_way or not any(vertical):
        return v2.decision(left, right, ways, portals)
    a, b = (approach_floor(state, ways, nodes) for state in (left, right))
    if a is None or b is None:
        return "review_unresolved_landing"
    if a != b:
        return "blocked_different_landings"
    if left[2] != right[2]:
        if (left[:3], right[:3]) in portals:
            return "retained_v1_portal"
        return "review_different_layer"
    return (
        "same_vertical_landing" if all(vertical) else "incline_supported_stair_landing"
    )


def build(v1):
    """Preserve v1 physical arcs and split vertical junctions before evaluating turns."""
    states = {tuple(row["id"]): row for row in v1["graph"]["nodes"]}
    split = {
        node
        for node, count in Counter(state[0] for state in states).items()
        if count > 1
    }
    ways, nodes = v1["source_ways"], v1["source_nodes"]
    physical = [edge for edge in v1["graph"]["edges"] if "way" in edge]
    incident = defaultdict(set)
    vertical = {way for way, (_, tags) in ways.items() if vertical_way(tags)}
    for edge in physical:
        incident[edge["source"][0]].add(edge["way"])
        incident[edge["target"][0]].add(edge["way"])
    split.update(
        node
        for node, incident_ways in incident.items()
        if len(incident_ways) > 1 and incident_ways & vertical
    )
    portals = {
        (tuple(edge["source"]), tuple(edge["target"]))
        for edge in v1["graph"]["edges"]
        if "transfer" in edge
    }
    incoming, outgoing = defaultdict(set), defaultdict(set)
    graph = nx.MultiDiGraph()
    for edge in physical:
        original_a, original_b = tuple(edge["source"]), tuple(edge["target"])
        way = edge["way"]
        endpoints = []
        for state, direction, inventory in (
            (original_a, "out", outgoing),
            (original_b, "in", incoming),
        ):
            key = state
            if state[0] in split:
                key = (*state, way, direction)
                inventory[state[0]].add(key)
            if key not in graph:
                attrs = {axis: states[state][axis] for axis in ("x", "y")}
                if len(key) == 5 and way in vertical:
                    floor = approach_floor(key, ways, nodes)
                    attrs["landing_floor"] = None if floor is None else str(floor)
                graph.add_node(key, **attrs)
            endpoints.append(key)
        attrs = {
            key: value
            for key, value in edge.items()
            if key not in {"key", "source", "target"}
        }
        graph.add_edge(*endpoints, key=edge["key"], **attrs)

    ledger = []
    for node in sorted(split, key=int):
        for a, b in product(sorted(incoming[node]), sorted(outgoing[node])):
            reason = movement(a, b, ways, nodes, portals)
            allowed = not reason.startswith(("review_", "blocked_"))
            ledger.append((a, b, reason, allowed))
            if allowed:
                graph.add_edge(a, b, key="movement", length=0.0, transfer=reason)
    return graph, ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("v1", "v2", "study", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if checksum(args.v1) != v2.V1_SHA or checksum(args.v2) != V2_SHA:
        raise ValueError("Unexpected baseline artifact")
    baseline = json.loads(args.v1.read_bytes())
    original = baseline["manifest"]
    study = args.study / "study.json"
    manifest = json.loads(study.read_bytes())
    (pbf,) = (name for name in manifest["osm_raw_paths"] if name.endswith(".pbf"))
    for name, path in (
        ("study", study),
        ("pbf", safe_file(args.study, pbf)),
        ("gpkg", safe_file(args.study, "osm/features.gpkg")),
    ):
        if checksum(path) != original[f"{name}_sha256"]:
            raise ValueError(f"Frozen {name} differs from the baseline")
    graph, ledger = build(baseline)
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
            "schema_version": 3,
            "policy": POLICY,
            "counts": counts,
            "v1_sha256": v2.V1_SHA,
            "v2_sha256": V2_SHA,
            "builder_sha256": checksum(Path(__file__)),
            "v2_policy_source_sha256": checksum(Path(v2.__file__)),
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
