"""Build and validate directed walking graph states, arcs and movements."""

import re
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import pairwise, product
from math import hypot, isclose, isfinite

import networkx as nx
from pyproj import Transformer

from uas_planner.pedestrian.network import access as pedestrian_access
from uas_planner.pedestrian.network.access import floor_label, shelter_state
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)


def incline_direction(value, *, wp1):
    if value in ("up", "down"):
        return value
    if wp1 and value and re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?[%°]", value):
        slope = Decimal(value[:-1])
        if slope:
            return "up" if slope > 0 else "down"
    return None


def vertical_way(tags, *, wp1=False):
    connector = (
        pedestrian_access.vertical_connector(tags)
        if wp1
        else tags.get("highway") == "steps" or tags.get("ramp") == "yes"
    )
    return ";" in tags.get("level", "") and connector


def endpoint_floor(node, refs, tags, node_tags, *, policy, wp1=False):
    """Infer a landing only at an endpoint, with consistent source evidence."""
    values = policy.floors(tags.get("level"))
    if not values or refs[0] == refs[-1] or int(node) not in (refs[0], refs[-1]):
        return None
    if wp1 and refs.count(int(node)) != 1:
        return None
    explicit = policy.floors(node_tags.get("level"))
    inferred = None
    incline = incline_direction(tags.get("incline"), wp1=wp1)
    if len(values) == 2 and max(values) - min(values) == 1 and incline is not None:
        upper = (int(node) == refs[-1]) == (incline == "up")
        inferred = max(values) if upper else min(values)
    if node_tags.get("level") is not None:
        if not explicit or len(explicit) != 1 or not explicit <= values:
            return None
        floor = next(iter(explicit))
        return floor if inferred is None or inferred == floor else None
    return inferred


def approach_floor(state, ways, nodes, *, policy, wp1=False):
    node, raw, _, way = state[:4]
    refs, tags = ways[way]
    if vertical_way(tags, wp1=wp1):
        return endpoint_floor(node, refs, tags, nodes[node][2], policy=policy, wp1=wp1)
    return ordinary_floor(raw, nodes[node][2], policy=policy)


def ordinary_floor(raw, node_tags, *, policy):
    values = policy.floors(raw)
    tag = node_tags.get("level")
    if tag is not None:
        explicit = policy.floors(tag)
        if not explicit or len(explicit) != 1 or (values is not None and not explicit <= values):
            return None
        return next(iter(explicit))
    return next(iter(values)) if values and len(values) == 1 else None


def movement(left, right, ways, nodes, portals, *, policy, wp1=False):
    a_way, b_way = left[3], right[3]
    vertical = tuple(vertical_way(ways[way][1], wp1=wp1) for way in (a_way, b_way))
    if a_way == b_way:
        return policy.decision(left, right, ways, portals)
    if not any(vertical):
        if (
            wp1
            and "level" in nodes[left[0]][2]
            and any(
                approach_floor(state, ways, nodes, policy=policy, wp1=True) is None
                for state in (left, right)
            )
        ):
            return "review_conflicting_node_floor"
        return policy.decision(left, right, ways, portals)
    a, b = (approach_floor(state, ways, nodes, policy=policy, wp1=wp1) for state in (left, right))
    if a is None or b is None:
        return "review_unresolved_landing"
    if a != b:
        return "blocked_different_landings"
    if left[2] != right[2]:
        if (left[:3], right[:3]) in portals:
            return "retained_v1_portal"
        return "review_different_layer"
    if all(vertical):
        return "same_vertical_landing"
    return "matched_vertical_landing" if wp1 else "incline_supported_stair_landing"


def attachment_floor(state, way, ways, nodes, incident_ways, *, policy):
    """Retain a source-supported floor for each endpoint approach."""
    node, raw, layer = state
    floor = approach_floor((*state, way), ways, nodes, policy=policy, wp1=True)
    if floor is not None:
        return str(floor.normalize()) if floor else "0"
    if (
        not raw
        and layer == "0"
        and "level" not in nodes[node][2]
        and all(
            ways[other][1].get("indoor") in pedestrian_access.INACTIVE for other in incident_ways
        )
    ):
        return "0"
    return None


def build_movements(v1, physical_graph, *, policy, wp1=False):
    states = {tuple(row["id"]): row for row in physical_graph["nodes"]}
    split = {node for node, count in Counter(state[0] for state in states).items() if count > 1}
    ways, nodes = v1["source_ways"], v1["source_nodes"]
    physical = [edge for edge in physical_graph["edges"] if "way" in edge]
    incident = defaultdict(set)
    vertical = {way for way, (_, tags) in ways.items() if vertical_way(tags, wp1=wp1)}
    for edge in physical:
        incident[edge["source"][0]].add(edge["way"])
        incident[edge["target"][0]].add(edge["way"])
    split.update(
        node
        for node, incident_ways in incident.items()
        if len(incident_ways) > 1
        and (
            incident_ways & vertical
            or wp1
            and "level" in nodes[node][2]
            and any(
                ordinary_floor(ways[way][1].get("level"), nodes[node][2], policy=policy) is None
                for way in incident_ways
            )
        )
    )
    portals = {
        (tuple(edge["source"]), tuple(edge["target"]))
        for edge in physical_graph["edges"]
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
                    floor = approach_floor(key, ways, nodes, policy=policy, wp1=wp1)
                    attrs["landing_floor"] = None if floor is None else str(floor)
                if wp1:
                    attrs["endpoint_floor"] = attachment_floor(
                        state,
                        way,
                        ways,
                        nodes,
                        {way} if len(key) == 5 else incident[state[0]],
                        policy=policy,
                    )
                graph.add_node(key, **attrs)
            endpoints.append(key)
        attrs = {
            key: value for key, value in edge.items() if key not in {"key", "source", "target"}
        }
        graph.add_edge(*endpoints, key=edge["key"], **attrs)

    ledger = []
    for node in sorted(split, key=int):
        for a, b in product(sorted(incoming[node]), sorted(outgoing[node])):
            reason = movement(a, b, ways, nodes, portals, policy=policy, wp1=wp1)
            allowed = not reason.startswith(("review_", "blocked_"))
            ledger.append((a, b, reason, allowed))
            if allowed:
                graph.add_edge(a, b, key="movement", length=0.0, transfer=reason)
    return graph, ledger


def validate_graph_topology(artifact, topology):
    """Match physical arcs to their original ordered PBF node references and tags."""
    ways, nodes = topology["source_ways"], topology["source_nodes"]
    access = {
        (kind, ident, direction): reason
        for kind, ident, direction, reason in artifact["access_decisions"]
    }
    eligible_nodes = {node for node in nodes if access.get(("node", node, None)) == "allowed"}
    expected = {
        f"{way}:{index}:{direction}"
        for way, (refs, _) in ways.items()
        for direction in (1, -1)
        if access.get(("way", way, direction)) == "allowed"
        for index, (start, end) in enumerate(pairwise(map(str, refs)))
        if start != end and start in eligible_nodes and end in eligible_nodes
    }
    physical = 0
    for edge in artifact["graph"]["edges"]:
        if "way" not in edge:
            continue
        refs, tags = ways[edge["way"]]
        index, direction = edge["segment"], edge["direction"]
        pair = tuple(str(ref) for ref in refs[index : index + 2])
        ends = (edge["source"][0], edge["target"][0])
        if (
            edge["key"] not in expected
            or ends != (pair if direction == 1 else pair[::-1])
            or edge["shelter"] != shelter_state(tags)
        ):
            raise ValueError("WP1 physical arc differs from its original PBF way segment.")
        expected.remove(edge["key"])
        physical += 1
    if expected:
        raise ValueError("WP1 graph omits eligible PBF way segments.")
    states = artifact["graph"]["nodes"]
    ids = sorted({state["id"][0] for state in states}, key=int)
    if not set(ids) <= eligible_nodes:
        raise ValueError("WP1 node state has no eligible original PBF node.")
    project = Transformer.from_crs(4326, 25832, always_xy=True)
    xs, ys = project.transform(
        [nodes[node][0] / 1e7 for node in ids], [nodes[node][1] / 1e7 for node in ids]
    )
    positions = dict(zip(ids, zip(xs, ys, strict=True), strict=True))
    for state in states:
        x, y = positions[state["id"][0]]
        if hypot(x - state["x"], y - state["y"]) > 1e-7:
            raise ValueError("WP1 node state differs from its projected source coordinates.")
    return {"source_ways": len(ways), "source_nodes": len(nodes), "physical_arcs": physical}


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
