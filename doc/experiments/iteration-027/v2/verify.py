"""Check source arcs, historical endpoints, and directed reachability without rebuilding A1."""

import argparse
import csv
import io
import json
import zipfile
from collections import Counter, defaultdict
from functools import cache
from itertools import product
from math import hypot, isclose
from pathlib import Path

import networkx as nx
import pyarrow.parquet as pq
from pyproj import Transformer
from reconstruct import V1_SHA, decision, floors, landing
from uas_planner.core.geodata import checksum

TOLERANCE = 1e-7
SNAP_LIMIT_M = 150


def fixtures():
    assert floors("1;0;-1") == floors("-1;0;1")
    assert floors("") is None and floors("ground") is None
    stairs = {"highway": "steps", "incline": "up"}
    assert landing("1", [1, 2], stairs, floors("0;1")) == 0
    assert landing("2", [1, 2], stairs, floors("0;1")) == 1
    assert landing("1", [1, 2], {}, floors("0;1")) is None
    ways = {"a": [[1, 2], stairs], "b": [[1, 3], {"highway": "footway"}]}
    assert decision(("1", "0;1", "0", "a"), ("1", "0", "0", "b"), ways, set()) == (
        "incline_supported_stair_landing"
    )
    assert decision(("1", "0;1", "0", "a"), ("1", "1", "0", "b"), ways, set()) == (
        "review_multilevel"
    )
    assert decision(("1", "-1", "0", "a"), ("1", "0", "0", "b"), ways, set()) == (
        "blocked_incompatible_floors"
    )


def validate(v1, v2):
    expected = {edge["key"]: edge for edge in v1["graph"]["edges"] if "way" in edge}
    graph = nx.DiGraph()
    graph.add_nodes_from(
        (tuple(row["id"]), {"x": row["x"], "y": row["y"]})
        for row in v2["graph"]["nodes"]
    )
    movements = {
        (tuple(a), tuple(b)): reason
        for a, b, reason, allowed in v2["movements"]
        if allowed
    }
    for edge in v2["graph"]["edges"]:
        u, v = tuple(edge["source"]), tuple(edge["target"])
        if "way" in edge:
            old = expected.pop(edge["key"])
            assert list(u[:3]) == old["source"] and list(v[:3]) == old["target"]
            for field in ("way", "segment", "direction", "length", "shelter"):
                assert edge[field] == old[field]
            assert u[0] != v[0]
            coords_u, coords_v = graph.nodes[u], graph.nodes[v]
            assert (
                abs(
                    edge["length"]
                    - hypot(
                        coords_u["x"] - coords_v["x"], coords_u["y"] - coords_v["y"]
                    )
                )
                < TOLERANCE
            )
        else:
            assert u[0] == v[0] and u[-1] == "in" and v[-1] == "out"
            assert edge["length"] == 0 and movements.pop((u, v)) == edge["transfer"]
        if not graph.has_edge(u, v) or edge["length"] < graph[u][v]["weight"]:
            graph.add_edge(u, v, weight=edge["length"])
    assert not expected and not movements

    pairs = {
        (a[0], a[3], b[3]): reason
        for a, b, reason, allowed in v2["movements"]
        if allowed
    }
    for node, a, b, reason in [
        ("26882835", "29320720", "32954903", "shared_building_passage_ground_approach"),
        (
            "26882835",
            "29320720",
            "773815393",
            "shared_building_passage_ground_approach",
        ),
        ("26882835", "32954903", "773815393", "retained_v1_state"),
        ("14135124076", "1553635247", "1553635256", "incline_supported_stair_landing"),
        ("14135124079", "1553635249", "1554171596", "incline_supported_stair_landing"),
        ("562882372", "26572743", "26805269", "retained_v1_portal"),
    ]:
        assert pairs[node, a, b] == pairs[node, b, a] == reason, (node, a, b)
    tunnel = ("267283338", "-1", "-1")
    assert tunnel in graph and graph.degree(tunnel) >= 4
    assert not any({a, b} == {"1553635247", "1553635249"} for _, a, b in pairs)
    return graph


def attachments(v1, graph, geometry):
    """Match original source identities; historical anchors supply no new entrance evidence."""
    ways = v1["source_ways"]
    source = v1["source_nodes"]
    blocked = {
        node
        for kind, node, reason in v1["decisions"]
        if kind == "node" and reason == "excluded_access"
    }
    excluded_ways = {
        way
        for kind, way, reason in v1["decisions"]
        if kind == "way"
        and reason in {"invalid_geometry", "unknown_direction", "excluded_walkability"}
    }
    refs = defaultdict(set)
    for way, (nodes, _) in ways.items():
        if way not in excluded_ways:
            for node in map(str, nodes):
                refs[tuple(source[node][:2])].add(node)
    states = defaultdict(list)
    for state in graph:
        states[state[0]].append(state)
    old = pq.read_table(geometry).to_pandas()
    old = old[old.a1_surface_node_id.notna()]
    inverse = Transformer.from_crs(25832, 4326, always_xy=True)
    xs, ys = inverse.transform(old.x_m.to_numpy(), old.y_m.to_numpy())
    old_states = defaultdict(list)
    for row in v1["graph"]["nodes"]:
        state = tuple(row["id"])
        old_states[state[0]].append(state)
    origin, destination, legacy = {}, {}, {}
    for key, x, y, mx, my in zip(
        old.a1_surface_node_id, xs, ys, old.x_m, old.y_m, strict=True
    ):
        ids = refs[round(x * 1e7), round(y * 1e7)]
        if len(ids) != 1:
            origin[key] = destination[key] = (
                "ambiguous_source" if ids else "absent_source"
            )
            legacy[key] = origin[key]
            continue
        node = next(iter(ids))
        old_choices = old_states[node]
        legacy[key] = (
            tuple(old_choices)
            if len(old_choices) == 1
            else "multiple_states"
            if old_choices
            else "denied_endpoint"
            if node in blocked
            else "absent_endpoint"
        )
        choices = states[node]
        if not choices:
            origin[key] = destination[key] = (
                "denied_endpoint" if node in blocked else "absent_endpoint"
            )
            continue
        # The historical surface anchor can support a ground approach at the same
        # source node. It cannot provide evidence for choosing a separate floor.
        base = {state[:3] for state in choices}
        ground = {state for state in base if state[2] == "0" and state[1] in ("", "0")}
        if not ground:
            origin[key] = destination[key] = "entry_evidence_required"
            continue
        if len(ground) != 1:
            out = [s for s in choices if s[:3] in ground and s[-1] == "out"]
            arrivals = [s for s in choices if s[:3] in ground and s[-1] == "in"]
            if (
                not out
                or not arrivals
                or any(not graph.has_edge(a, b) for a, b in product(arrivals, out))
            ):
                origin[key] = destination[key] = "ambiguous_ground_approach"
                continue
        ground_states = [
            s
            for s in choices
            if s[:3] in ground
            and hypot(mx - graph.nodes[s]["x"], my - graph.nodes[s]["y"])
            <= SNAP_LIMIT_M
        ]
        origin[key] = (
            tuple(
                s
                for s in ground_states
                if graph.out_degree(s) and (len(s) == 3 or s[-1] == "out")
            )
            or "no_eligible_departure"
        )
        destination[key] = (
            tuple(
                s
                for s in ground_states
                if graph.in_degree(s) and (len(s) == 3 or s[-1] == "in")
            )
            or "no_eligible_arrival"
        )
    topology_origin, topology_destination = {}, {}
    for key, match in legacy.items():
        if isinstance(match, str):
            topology_origin[key] = topology_destination[key] = match
            continue
        matching = [state for state in states[match[0][0]] if state[:3] == match[0]]
        topology_origin[key] = (
            tuple(state for state in matching if len(state) == 3 or state[-1] == "out")
            or "no_eligible_departure"
        )
        topology_destination[key] = (
            tuple(state for state in matching if len(state) == 3 or state[-1] == "in")
            or "no_eligible_arrival"
        )
    return origin, destination, legacy, topology_origin, topology_destination


def components(graph):
    dag = nx.condensation(graph)
    index = dag.graph["mapping"]
    weak = {
        node: idx
        for idx, group in enumerate(nx.weakly_connected_components(dag))
        for node in group
    }

    @cache
    def reachable(node):
        return nx.descendants(dag, node) | {node}

    def classify(a, b):
        if isinstance(a, str) or isinstance(b, str):
            return "unmapped"
        sources, targets = {index[s] for s in a}, {index[s] for s in b}
        if any(reachable(i) & targets for i in sources):
            return "reachable"
        if {weak[i] for i in sources} & {weak[i] for i in targets}:
            return "direction_only"
        return "separate_components"

    return classify


def distances(graph, starts, ends):
    # Temporary terminal vertices support multiple eligible approaches without
    # connecting their floors or oriented states for through traffic.
    start, end = object(), object()
    graph.add_weighted_edges_from((start, s, 0) for s in starts)
    graph.add_weighted_edges_from((s, end, 0) for s in ends)
    try:
        try:
            dijkstra = nx.bidirectional_dijkstra(graph, start, end)[0]
        except nx.NetworkXNoPath:
            dijkstra = None

        def estimate(node, _):
            if node is start or node is end:
                return 0
            xy = graph.nodes[node]
            return min(
                hypot(xy["x"] - graph.nodes[s]["x"], xy["y"] - graph.nodes[s]["y"])
                for s in ends
            ) * (1 - 1e-10)

        try:
            astar = nx.astar_path_length(graph, start, end, heuristic=estimate)
        except nx.NetworkXNoPath:
            astar = None
        if dijkstra is None or astar is None:
            assert dijkstra is astar
            return None, 0.0
        assert isclose(dijkstra, astar, rel_tol=0, abs_tol=TOLERANCE)
        return dijkstra, abs(dijkstra - astar)
    finally:
        graph.remove_nodes_from((start, end))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("v1", "v2", "audit", "geometry", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    fixtures()
    assert checksum(args.v1) == V1_SHA
    v1, v2 = (json.loads(path.read_bytes()) for path in (args.v1, args.v2))
    assert v2["manifest"]["v1_sha256"] == V1_SHA
    graph = validate(v1, v2)
    print(
        "Physical arc conservation and required/forbidden junction probes passed.",
        flush=True,
    )
    origin, destination, legacy, topology_origin, topology_destination = attachments(
        v1, graph, args.geometry
    )
    classify = components(graph)
    old_graph = nx.DiGraph()
    old_graph.add_nodes_from(tuple(row["id"]) for row in v1["graph"]["nodes"])
    old_graph.add_edges_from(
        (tuple(edge["source"]), tuple(edge["target"])) for edge in v1["graph"]["edges"]
    )
    classify_v1 = components(old_graph)
    del old_graph
    audit = args.audit
    receipts = json.loads((audit.parent / "phase2/receipts.json").read_bytes())[
        "artifacts"
    ]
    k20, k6 = (
        Path(receipts["K20"]["path"]),
        Path(receipts["K6"]["path"]) / "walking_paths.parquet",
    )
    assert checksum(k20) == receipts["K20"]["zip_sha256"]
    assert checksum(k6) == receipts["K6"]["files"][k6.name]
    assert checksum(args.geometry) == receipts["geometry"]["files"]["nodes.parquet"]
    columns = ["path_id", "origin_id", "destination_id", "path_length_m"]
    with zipfile.ZipFile(k20) as archive:
        rows = pq.read_table(
            io.BytesIO(archive.read("walking_paths.parquet")), columns=columns
        ).to_pandas()
    k6_rows = pq.read_table(k6, columns=columns).to_pandas()
    with (audit / "od.csv").open(newline="", encoding="utf-8") as file:
        probes = list(csv.DictReader(file))
    with (audit / "disconnects.csv").open(newline="", encoding="utf-8") as file:
        disconnects = {row["path_id"]: row for row in csv.DictReader(file)}
    assert len(disconnects) == 2757 and len(rows) == 206601
    args.output.mkdir()
    counts, endpoint_reasons, disconnect_results = Counter(), Counter(), Counter()
    v1_counts, status_changes, topology_changes = Counter(), Counter(), Counter()
    with (args.output / "k20-screen.csv").open(
        "x", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "path_id",
                "v1_status",
                "v2_status_using_v1_anchors",
                "v2_status",
                "origin_reason",
                "destination_reason",
                "v1_old_path_break",
            ]
        )
        for row in rows.itertuples(index=False):
            a, b = origin[row.origin_id], destination[row.destination_id]
            status = classify(a, b)
            before = classify_v1(legacy[row.origin_id], legacy[row.destination_id])
            topology = classify(
                topology_origin[row.origin_id], topology_destination[row.destination_id]
            )
            counts[status] += 1
            v1_counts[before] += 1
            status_changes[f"{before} -> {status}"] += 1
            topology_changes[f"{before} -> {topology}"] += 1
            reasons = tuple(s if isinstance(s, str) else "" for s in (a, b))
            if status == "unmapped":
                endpoint_reasons["+".join(sorted(set(filter(None, reasons))))] += 1
            old = disconnects.get(row.path_id, {}).get("observed_breaks", "")
            if old:
                disconnect_results[f"{old}: {status}"] += 1
            writer.writerow([row.path_id, before, topology, status, *reasons, old])
    print("K20 screen:", dict(counts), flush=True)
    datasets = {"K20": rows.set_index("path_id"), "K6": k6_rows.set_index("path_id")}
    summary, crossings, solver_delta = Counter(), Counter(), 0.0
    with (args.output / "od-probes.csv").open(
        "x", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "archive",
                "path_id",
                "probe",
                "frozen_m",
                "v1_status",
                "v1_m",
                "v2_status",
                "v2_m",
                "origin_reason",
                "destination_reason",
                "threshold_change",
            ]
        )
        for i, probe in enumerate(probes, start=1):
            label, pid = probe["archive"], probe["path_id"]
            row = datasets[label].loc[pid]
            a, b = origin[row.origin_id], destination[row.destination_id]
            status = classify(a, b)
            d = None
            if status == "reachable":
                d, delta = distances(graph, a, b)
                assert d is not None
                solver_delta = max(solver_delta, delta)
                status = (
                    "same"
                    if abs(d - row.path_length_m) < TOLERANCE
                    else "longer"
                    if d > row.path_length_m
                    else "shorter"
                )
            threshold = 5000 if label == "K20" else 2500
            crossing = ""
            if d is not None and (d > threshold) != (row.path_length_m > threshold):
                crossing = "above_limit" if d > threshold else "within_limit"
                crossings[f"{label}: {crossing}"] += 1
            summary[f"{label} {probe['probe']}: {status}"] += 1
            writer.writerow(
                [
                    label,
                    pid,
                    probe["probe"],
                    row.path_length_m,
                    probe["status"],
                    probe["v1_m"],
                    status,
                    d,
                    a if isinstance(a, str) else "",
                    b if isinstance(b, str) else "",
                    crossing,
                ]
            )
            if i % 100 == 0:
                print(f"Checked {i} distance probes.", flush=True)
    old_screen = json.loads((audit / "screen.json").read_bytes())["all"]
    assert dict(v1_counts) == old_screen
    stair = datasets["K20"].loc["109239:46576"]
    a, b = topology_origin[stair.origin_id], topology_destination[stair.destination_id]
    stair_status = classify(a, b)
    stair_distance = distances(graph, a, b)[0] if stair_status == "reachable" else None
    matrix = {}
    for key in sorted(old_screen.keys() | counts.keys()):
        old, new = old_screen.get(key, 0), counts[key]
        frozen = len(rows) if key == "reachable" else 0
        matrix[key] = {
            "frozen_stored_paths": frozen,
            "v1": old,
            "v2": new,
            "v2_minus_v1": new - old,
            "relative_to_v1": (new - old) / old if old else None,
        }
    report = {
        "hashes": {
            key: checksum(path)
            for key, path in (
                ("v1", args.v1),
                ("v2", args.v2),
                ("k20", k20),
                ("k6_paths", k6),
                ("geometry", args.geometry),
                ("validator", Path(__file__)),
            )
        },
        "matrix": matrix,
        "status_changes": dict(status_changes),
        "status_changes_using_v1_anchors": dict(topology_changes),
        "stair_probe_using_v1_anchors": {
            "status": stair_status,
            "distance_m": stair_distance,
        },
        "endpoint_reasons": dict(endpoint_reasons),
        "additional_disconnects": dict(disconnect_results),
        "distance_probes": dict(summary),
        "threshold_crossings": dict(crossings),
        "max_solver_delta_m": solver_delta,
        "graph_counts": v2["manifest"]["counts"],
    }
    (args.output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["matrix"], indent=2))


if __name__ == "__main__":
    main()
