"""Load a source-bound WP1 graph and attach spatial A1 origins and destinations."""

from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from itertools import product
from json import loads
from math import hypot, isclose, isfinite
from pathlib import Path

import networkx as nx
from shapely import STRtree, points

from uas_planner.acquisition.pedestrian_network import GPKG
from uas_planner.core.pedestrian_access import (
    INACTIVE,
    WP1_ENDPOINT_POLICY,
    WP1_POLICY,
    assess_access,
)
from uas_planner.core.pedestrian_exposure import SNAP_LIMIT_M
from uas_planner.storage.provenance import file_evidence


def floor_label(raw):
    try:
        floor = Decimal(raw)
    except (InvalidOperation, TypeError):
        return None
    if not floor.is_finite():
        return None
    return str(floor.normalize()) if floor else "0"


def load_walking_network(path, study_sha256, study):
    """Verify the graph format and its source receipts before exposing it to routing."""
    path = Path(path).resolve()
    raw = path.read_bytes()
    evidence = file_evidence("walking_network", path, expected=sha256(raw).hexdigest())
    artifact = loads(raw)
    manifest = artifact["manifest"]
    if (
        manifest.get("policy") != WP1_POLICY
        or manifest.get("schema_version") != 4
        or manifest.get("endpoint_policy") != WP1_ENDPOINT_POLICY
        or manifest.get("crs") != "EPSG:25832"
    ):
        raise ValueError("A1 requires a WP1 directed walking graph with endpoint floor evidence.")
    pbf = [name for name in study.get("osm_raw_paths", ()) if name.endswith(".pbf")]
    receipts = {item["path"]: item["sha256"] for item in study["files"]}
    if (
        len(pbf) != 1
        or manifest.get("study_sha256") != study_sha256
        or manifest.get("gpkg_sha256") != receipts.get(GPKG)
        or manifest.get("pbf_sha256") != receipts.get(pbf[0])
        or not receipts.get(GPKG)
        or not receipts.get(pbf[0])
    ):
        raise ValueError("WP1 walking graph does not match the saved study and OSM receipts.")
    try:
        graph, access = decode_walking_graph(artifact)
    except (TypeError, KeyError) as exc:
        raise ValueError(f"Malformed WP1 walking graph: {exc}") from exc
    return (
        graph,
        access,
        evidence,
        {
            "graph_type": "source_id_directed_multigraph",
            "policy": WP1_POLICY,
            "endpoint_policy": WP1_ENDPOINT_POLICY,
            "sha256": evidence.record["sha256"],
        },
    )


def decode_walking_graph(artifact):
    payload = artifact["graph"]
    if payload.get("directed") is not True or payload.get("multigraph") is not True:
        raise ValueError("WP1 requires a directed multigraph.")
    access = {}
    for kind, identifier, direction, reason in artifact["access_decisions"]:
        key = (kind, identifier, direction)
        if key in access:
            raise ValueError("Duplicate WP1 access decision.")
        access[key] = reason
    movements = {}
    for left, right, reason, allowed in artifact["movements"]:
        if allowed is True:
            if (
                not isinstance(reason, str)
                or not reason
                or reason.startswith(("review_", "blocked_"))
            ):
                raise ValueError("Invalid allowed WP1 movement.")
            key = (tuple(left), tuple(right))
            if key in movements:
                raise ValueError("Duplicate allowed WP1 movement.")
            movements[key] = reason

    graph = nx.MultiDiGraph()
    nodes = {}
    coordinates = {}
    for row in payload["nodes"]:
        state = tuple(row["id"])
        xy = row["x"], row["y"]
        floor = row["endpoint_floor"]
        if (
            len(state) not in (3, 5)
            or any(not isinstance(token, str) for token in state)
            or not state[0].isdecimal()
            or (len(state) == 5 and (not state[3].isdecimal() or state[4] not in {"in", "out"}))
            or not all(isinstance(value, (float, int)) and isfinite(value) for value in xy)
            or (floor is not None and (not isinstance(floor, str) or floor_label(floor) != floor))
            or state in nodes
            or coordinates.setdefault(state[0], xy) != xy
            or access.get(("node", state[0], None)) != "allowed"
        ):
            raise ValueError("Invalid WP1 node state.")
        node = (*xy, *state)
        nodes[state] = node
        graph.add_node(node, source_state=state, endpoint_floor=floor)

    arc_ids = set()
    for edge in sorted(
        payload["edges"], key=lambda row: (row["source"], row["target"], row["key"])
    ):
        left, right = tuple(edge["source"]), tuple(edge["target"])
        start, end = nodes[left], nodes[right]
        key, length = edge["key"], edge["length"]
        if not isinstance(length, (int, float)) or not isfinite(length) or length < 0:
            raise ValueError("Invalid WP1 arc length.")
        if "way" in edge:
            way, segment, direction = edge["way"], edge["segment"], edge["direction"]
            if (
                not isinstance(way, str)
                or not way.isdecimal()
                or type(segment) is not int
                or segment < 0
                or type(direction) is not int
                or direction not in (-1, 1)
                or key != f"{way}:{segment}:{direction}"
                or key in arc_ids
                or "transfer" in edge
                or left[0] == right[0]
                or (len(left) == 5 and left[3:] != (way, "out"))
                or (len(right) == 5 and right[3:] != (way, "in"))
                or access.get(("way", way, direction)) != "allowed"
                or edge.get("shelter") not in {"covered", "outdoor", "uncertain"}
                or not isclose(
                    length, hypot(start[0] - end[0], start[1] - end[1]), rel_tol=0, abs_tol=1e-7
                )
            ):
                raise ValueError("Invalid WP1 physical arc.")
            arc_ids.add(key)
            graph.add_edge(start, end, key=key, length=length, shelter=edge["shelter"])
        else:
            if (
                key != "movement"
                or length != 0
                or left[0] != right[0]
                or len(left) != 5
                or len(right) != 5
                or left[4] != "in"
                or right[4] != "out"
                or not isinstance(edge.get("transfer"), str)
                or movements.pop((left, right), None) != edge["transfer"]
            ):
                raise ValueError("Invalid WP1 transfer arc.")
            graph.add_edge(start, end, key=key, length=0.0, transfer=edge["transfer"])
    if movements or not arc_ids:
        raise ValueError("WP1 graph is missing allowed movements or physical arcs.")
    return graph, access


def nearest_ground(nodes):
    tree = STRtree(points([node[:2] for node in nodes])) if nodes else None

    def snap(point):
        if tree is None:
            return None
        indices = tree.query_nearest(point, max_distance=SNAP_LIMIT_M)
        if len(indices) == 1:
            return nodes[int(indices[0])]
        return None

    return snap


def terminal(graph, members, key, *, arrival):
    if len(members) == 1:
        return members[0]
    node = (*members[0][:2], *key, "endpoint", "arrival" if arrival else "departure")
    graph.add_node(node)
    for approach in members:
        start, end = (approach, node) if arrival else (node, approach)
        graph.add_edge(start, end, key="attachment", length=0.0, attachment=True)
    return node


def attach_walking_endpoints(graph, access, facilities):
    """Make role-specific terminals without introducing through connections."""
    groups = defaultdict(list)
    for node, data in graph.nodes(data=True):
        if data["endpoint_floor"] is not None:
            groups[data["source_state"][0], data["endpoint_floor"]].append(node)
    origin_nodes, ground_destinations, arrival_nodes, node_ids = [], [], {}, {}
    decisions = Counter()
    for key, states in sorted(groups.items()):
        states.sort()
        arrivals = [
            state
            for state in states
            if graph.in_degree(state) and (len(state) == 5 or state[-1] == "in")
        ]
        departures = [
            state
            for state in states
            if graph.out_degree(state) and (len(state) == 5 or state[-1] == "out")
        ]
        if len(states) > 1 and (
            not arrivals
            or not departures
            or any(a != b and not graph.has_edge(a, b) for a, b in product(arrivals, departures))
        ):
            decisions["ambiguous_approach_group"] += 1
            continue
        ground = key[1] == "0" and any(state[4] == "0" for state in states)
        if arrivals:
            node = terminal(graph, arrivals, key, arrival=True)
            arrival_nodes[key] = node
            node_ids[node] = "@".join(key)
            if ground:
                ground_destinations.append(node)
        if ground and departures:
            node = terminal(graph, departures, key, arrival=False)
            node_ids[node] = "@".join(key)
            origin_nodes.append(node)
    snap_destination = nearest_ground(ground_destinations)
    ground_arrivals = set(ground_destinations)
    evidence_nodes = {identifier for kind, identifier, _ in access if kind == "node"}
    attached = []
    for (kind, identifier), (geom, tags, uses) in sorted(facilities.items()):
        reason = assess_access(tags)
        raw_floor = tags.get("level")
        floor = floor_label(raw_floor) if raw_floor is not None else "0"
        if reason != "allowed":
            decisions[reason] += 1
            continue
        if floor is None:
            decisions["destination_floor_unresolved"] += 1
            continue
        point = geom.representative_point()
        structural = any(
            tags.get(tag) not in INACTIVE for tag in ("indoor", "layer", "location", "entrance")
        )
        if kind == "node" and identifier in evidence_nodes:
            node = arrival_nodes.get((identifier, floor))
            if (
                node is None
                or (raw_floor is None and (structural or node not in ground_arrivals))
                or hypot(point.x - node[0], point.y - node[1]) > SNAP_LIMIT_M
            ):
                decisions["source_node_has_no_matching_arrival"] += 1
                continue
        else:
            if floor != "0" or structural:
                decisions["destination_entrance_evidence_required"] += 1
                continue
            node = snap_destination(point)
            if node is None:
                decisions["no_unique_ground_arrival_within_snap_limit"] += 1
                continue
        decisions["attached_destinations"] += 1
        attached.append((node, uses))
    nx.set_node_attributes(graph, node_ids, "anchor_id")
    return node_ids, nearest_ground(origin_nodes), attached, dict(decisions)
