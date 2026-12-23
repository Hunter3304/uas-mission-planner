"""Select destinations and reconstruct ordered walking paths and segments."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from functools import lru_cache
from heapq import heappop, heappush
from math import fsum, isclose

import networkx as nx
from shapely import LineString, STRtree, linestrings

from uas_planner.core.line_parts import partition_line
from uas_planner.pedestrian.destinations.weights import DISTANCE_DECAY_M, destination_weights
from uas_planner.pedestrian.network.attachments import surface_node_snapper
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)

WALK_LIMIT_M = 2500
DESTINATION_LIMIT = 6
CANDIDATE_SELECTION_STRATEGY = (
    "Select up to max_destinations eligible nodes by shortest walking-network distance within "
    "walk_limit_m, excluding the origin and breaking distance ties by node order."
)
DESTINATION_ATTRACTIVENESS_RULE = (
    "Sum the number of eligible purpose categories on each OSM destination feature snapped "
    "to the node. Separate features can contribute the same category."
)


def validate_destination_limit(max_destinations):
    if type(max_destinations) is not int or max_destinations < 1:
        raise ValueError("max_destinations must be a positive integer.")


def walking_neighbors(graph, node):
    """Yield directed adjacencies with a predecessor that retains the selected arc."""
    if graph.is_multigraph():
        for neighbor, edges in graph[node].items():
            for key, edge in edges.items():
                yield neighbor, edge["length"], (node, key)
    else:
        for neighbor, edge in graph[node].items():
            yield neighbor, edge["length"], node


def different_walking_anchor(graph, origin, destination):
    if origin == destination:
        return False
    if graph.is_multigraph():
        source_id = graph.nodes[origin].get("anchor_id")
        return source_id is None or source_id != graph.nodes[destination].get("anchor_id")
    return True


def nearby_destinations(
    graph, origin, destination_nodes, *, max_destinations=DESTINATION_LIMIT, walk_limit_m=None
):
    """Settle routes only as far as the nearest eligible destinations."""
    if walk_limit_m is None:
        walk_limit_m = WALK_LIMIT_M
    previous = {}
    distances = {origin: 0.0}
    queue = [(0.0, origin)]
    chosen = []
    while queue and len(chosen) < max_destinations:
        distance, node = heappop(queue)
        if distance != distances[node]:
            continue
        if (
            node in destination_nodes
            and (distance > 0 or not graph.is_multigraph())
            and different_walking_anchor(graph, origin, node)
        ):
            chosen.append((distance, node, destination_nodes[node]))
        for neighbor, arc_length, predecessor in walking_neighbors(graph, node):
            length = distance + arc_length
            if length <= walk_limit_m and length < distances.get(neighbor, float("inf")):
                distances[neighbor] = length
                previous[neighbor] = predecessor
                heappush(queue, (length, neighbor))
    return chosen, previous


def assign_walking_paths(
    cells,
    daily_departures,
    graph,
    destinations,
    *,
    max_destinations=DESTINATION_LIMIT,
    capture=None,
    capture_origin=None,
    visit_origin=None,
    tree=None,
    select_destinations=nearby_destinations,
    weight_paths=True,
    directed_attachments=None,
    capture_arc=None,
):
    """Assign origins and destinations, with optional path streaming for consumers."""
    if directed_attachments is None:
        if not isinstance(graph, nx.Graph) or graph.is_directed() or graph.is_multigraph():
            raise ValueError("Undirected simple graph required without directed attachments.")
    elif not isinstance(graph, nx.MultiDiGraph):
        raise ValueError("Directed attachments require a directed multigraph.")
    elif (
        not isinstance(directed_attachments, (tuple, list))
        or len(directed_attachments) != 2
        or not isinstance(directed_attachments[0], Mapping)
        or not callable(directed_attachments[1])
    ):
        raise ValueError("Directed attachments require a node-ID mapping and a snap callable.")
    validate_destination_limit(max_destinations)
    origin_departures = defaultdict(list)
    unavailable = {i: "ghsl_coverage" for i, cell in enumerate(cells) if cell[2] is None}
    missed = Counter()
    unassigned = {}
    if directed_attachments is None:
        surface_nodes, snap = surface_node_snapper(graph)
        node_ids = (
            {node: str(i) for i, node in enumerate(surface_nodes)}
            if capture is not None or capture_origin is not None
            else {}
        )
    else:
        node_ids, snap = directed_attachments

    for index, ((polygon, cell_id, _), departures) in enumerate(
        zip(cells, daily_departures, strict=True)
    ):
        node = None
        if index not in unavailable and (departures != 0 or capture_origin is not None):
            node = snap(polygon.representative_point())
        if capture_origin is not None:
            capture_origin(cell_id, node_ids.get(node))
        if departures == 0:
            continue
        if index in unavailable:
            missed["incomplete_ghsl"] += departures
            unassigned[index] = ("incomplete_ghsl", departures)
            continue
        if node is None:
            unavailable[index] = "no_mapped_connection"
            missed["no_mapped_connection"] += departures
            unassigned[index] = ("no_mapped_connection", departures)
        else:
            origin_departures[node].append((index, departures))

    destination_nodes = Counter()
    destination_types = defaultdict(set)
    for feature, uses in destinations:
        node = snap(feature.representative_point()) if directed_attachments is None else feature
        if node is not None:
            destination_nodes[node] += len(uses)
            if capture is not None:
                destination_types[node].update(uses)

    if tree is None:
        tree = STRtree([polygon for polygon, _, _ in cells])
    shelter_unknown = []
    outdoor_edges = []
    for start, end, edge in graph.edges(data=True):
        if directed_attachments is not None and (edge["length"] == 0 or "shelter" not in edge):
            continue
        segment = (start[:2], end[:2])
        if edge["shelter"] == "uncertain":
            shelter_unknown.append(segment)
        elif edge["shelter"] == "outdoor":
            outdoor_edges.append(segment)
    uncertain_cells = _intersected_cells(tree, shelter_unknown)
    for index in uncertain_cells:
        unavailable.setdefault(index, "uncertain_path_shelter")

    @lru_cache(maxsize=60_000)
    def ordered_edge(start, end):
        line = LineString((start[:2], end[:2]))
        candidates = sorted(int(i) for i in tree.query(line, predicate="intersects"))
        return partition_line(line, [(cells[i][1], cells[i][0]) for i in candidates])

    def ordered_path(origin, destination, previous, path):
        edges = []
        while destination != origin:
            if directed_attachments is None:
                start, key = previous[destination], None
            else:
                start, key = previous[destination]
            edges.append((start, destination, key))
            destination = start
        offset = 0.0
        arc_order = segment_order = 0
        for start, end, key in reversed(edges):
            edge = graph[start][end] if key is None else graph[start][end][key]
            if edge.get("attachment"):
                continue
            pieces = ordered_edge(start, end) if edge["length"] else ()
            if capture_arc is not None:
                capture_arc(
                    path["path_id"],
                    arc_order,
                    graph.nodes[start]["source_state"],
                    graph.nodes[end]["source_state"],
                    key,
                    edge,
                    offset,
                    segment_order,
                    len(pieces),
                )
            arc_order += 1
            segment_order += len(pieces)
            for entry, exit_, cell_id in pieces:
                yield {
                    "cell_id": cell_id,
                    "segment_length_m": exit_ - entry,
                    "entry_distance_m": offset + entry,
                    "exit_distance_m": offset + exit_,
                    "segment_status": edge["shelter"] if cell_id is not None else "outside",
                    "shelter_status": edge["shelter"],
                }
            offset += edge["length"]
        if not isclose(offset, path["path_length_m"], abs_tol=1e-7):
            raise ValueError("Walking path does not match the assigned distance.")

    for origin, origins in origin_departures.items():
        candidates, previous = select_destinations(
            graph, origin, destination_nodes, max_destinations=max_destinations
        )
        departures = fsum(budget for _, budget in origins)
        if not candidates:
            missed["no_reachable_destination"] += departures
            for index, budget in origins:
                unavailable.setdefault(index, "no_reachable_destination")
                unassigned[index] = ("no_reachable_destination", budget)
            continue
        if capture is not None:
            if weight_paths:
                weights, weight_sum = destination_weights(candidates, DISTANCE_DECAY_M)
            for index, (distance, node, capacity) in enumerate(candidates):
                path = {
                    "path_id": f"{node_ids[origin]}:{node_ids[node]}",
                    "origin_id": node_ids[origin],
                    "destination_id": node_ids[node],
                    "destination_type": sorted(destination_types[node]),
                    "path_length_m": distance,
                    "destination_attractiveness": capacity,
                }
                if weight_paths:
                    path["daily_trips"] = departures * weights[index] / weight_sum
                capture(
                    path,
                    ordered_path(origin, node, previous, path),
                )
        if visit_origin is not None:
            visit_origin(origin, candidates, previous, departures)

    diagnostics = {
        "walking_nodes": graph.number_of_nodes(),
        "walking_edges": graph.number_of_edges(),
        "cells_intersecting_outdoor_edges": len(_intersected_cells(tree, outdoor_edges)),
        "destination_nodes": len(destination_nodes),
        "residential_origin_nodes": len(origin_departures),
        "unavailable_cells": dict(Counter(unavailable.values())),
        "unresolved_origin_daily_departures": dict(missed),
    }
    return unavailable, diagnostics, unassigned, uncertain_cells


def _intersected_cells(tree, segments):
    if not segments:
        return set()
    return set(tree.query(linestrings(segments), predicate="intersects")[1].tolist())
