"""Attach walking origins and destination facilities to eligible graph approaches."""

from collections import Counter, defaultdict
from itertools import product
from math import hypot, isfinite
from numbers import Real

import networkx as nx
from shapely import STRtree, points

from uas_planner.pedestrian.network.access import INACTIVE, assess_access, floor_label
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)

SNAP_LIMIT_M = 150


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


def attach_walking_endpoints(graph, access, facilities, *, facility_locations=None):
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
            tags.get(tag) not in INACTIVE
            for tag in ("indoor", "layer", "location", "entrance", "bridge", "tunnel")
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
        if facility_locations is not None:
            facility_locations[kind, identifier] = (
                node_ids[node],
                point,
                hypot(point.x - node[0], point.y - node[1]),
                node[:2],
            )
    nx.set_node_attributes(graph, node_ids, "anchor_id")
    return node_ids, nearest_ground(origin_nodes), attached, dict(decisions)


def surface_node_snapper(graph):
    """Snap only on the historical undirected coordinate-and-layer graph."""
    if not isinstance(graph, nx.Graph) or graph.is_directed() or graph.is_multigraph():
        raise ValueError("Legacy surface snapping requires an undirected simple graph.")
    for node in graph:
        if (
            not isinstance(node, tuple)
            or len(node) != 3
            or not isinstance(node[2], str)
            or any(
                isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value)
                for value in node[:2]
            )
        ):
            raise ValueError("Legacy surface snapping requires (x, y, layer) nodes.")
    nodes = sorted(node for node in graph if node[2] == "0")
    tree = STRtree(points([node[:2] for node in nodes])) if nodes else None

    def snap(point):
        if tree is None:
            return None
        indices = tree.query_nearest(point, max_distance=SNAP_LIMIT_M)
        return nodes[int(min(indices))] if len(indices) else None

    return nodes, snap
