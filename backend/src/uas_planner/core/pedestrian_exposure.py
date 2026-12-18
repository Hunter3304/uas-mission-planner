"""Allocate resident walking budgets on the saved metric study grid."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from functools import lru_cache
from heapq import heappop, heappush
from math import fsum, hypot, isclose, isfinite
from numbers import Real

import networkx as nx
from shapely import LineString, STRtree, linestrings, points

from uas_planner.core.line_parts import partition_line

MODEL_VERSION = "pedestrian-exposure-150m-mid-public-v2"
WALK_LIMIT_M = 2500
SNAP_LIMIT_M = 150
DESTINATION_LIMIT = 6
DISTANCE_DECAY_M = 500
ALTERNATE_DECAY_M = 750
DISTANCE_DECAY_EXPONENT = 2
CANDIDATE_SELECTION_STRATEGY = (
    "Select up to max_destinations eligible nodes by shortest walking-network distance within "
    "walk_limit_m, excluding the origin and breaking distance ties by node order."
)
DESTINATION_ATTRACTIVENESS_RULE = (
    "Sum the number of eligible purpose categories on each OSM destination feature snapped "
    "to the node. Separate features can contribute the same category."
)
FOOT_ACCESS = {"yes", "designated", "permissive", "official"}
NO_ACCESS = {"no", "private", "customers", "permit", "delivery"}
WALK_HIGHWAYS = {
    "footway",
    "pedestrian",
    "path",
    "steps",
    "living_street",
    "residential",
    "service",
    "unclassified",
    "track",
}
SIDEWALK_HIGHWAYS = {"primary", "secondary", "tertiary", "trunk"}
SHELTER_KEYS = ("covered", "tunnel", "indoor")


def is_walkable(tags):
    highway = tags.get("highway")
    foot = tags.get("foot")
    if (
        highway in {None, "motorway", "motorway_link", "construction", "proposed"}
        or foot in NO_ACCESS
    ):
        return False
    if foot in FOOT_ACCESS:
        return True
    if tags.get("access") in NO_ACCESS or tags.get("service") in {"driveway", "parking_aisle"}:
        return False
    return highway in WALK_HIGHWAYS or (
        highway in SIDEWALK_HIGHWAYS and tags.get("sidewalk") in {"yes", "both", "left", "right"}
    )


def shelter_state(tags):
    values = {tags.get(key) for key in SHELTER_KEYS}
    if values.intersection({"unknown", "uncertain"}):
        return "uncertain"
    if values.difference({None, "", "no", "0", "false"}):
        return "covered"
    return "outdoor"


def destination_purposes(tags, *, apply_legacy_access=True):
    """Use only declared land use, functions and mapped places."""
    if apply_legacy_access and tags.get("access") in NO_ACCESS:
        return ()
    amenity, building, landuse = (tags.get(key) for key in ("amenity", "building", "landuse"))
    office = tags.get("office")
    if isinstance(office, str):
        office = office.strip().casefold()
    uses = set()
    if (
        (office and office not in ("no", "false", "0", "none", "off"))
        or building in {"office", "industrial", "warehouse", "commercial"}
        or landuse in {"commercial", "industrial"}
    ):
        uses.add("work")
    education = {"school", "college", "university", "kindergarten", "childcare"}
    if amenity in education or building in education:
        uses.add("education")
    if (
        tags.get("shop") not in (None, "", "no", "vacant")
        or building in {"retail", "supermarket"}
        or landuse == "retail"
        or amenity in {"pharmacy", "clinic", "hospital", "bank", "post_office", "marketplace"}
    ):
        uses.add("errands")
    if (
        tags.get("leisure")
        in {"park", "garden", "playground", "sports_centre", "pitch", "nature_reserve"}
        or tags.get("tourism") in {"attraction", "museum", "gallery"}
        or amenity in {"restaurant", "cafe", "library", "theatre", "community_centre"}
        or landuse in {"recreation_ground", "village_green"}
    ):
        uses.add("leisure")
    return tuple(sorted(uses))


def walking_graph(features):
    """Connect shared vertices of mapped ways, keeping elevated interiors separate."""
    graph = nx.Graph()
    for geom, tags in features:
        if not is_walkable(tags) or geom is None or geom.is_empty or not geom.is_valid:
            continue
        lines = geom.geoms if geom.geom_type == "MultiLineString" else (geom,)
        for line in lines:
            if line.geom_type != "LineString":
                continue
            coords = [(x, y) for x, y, *_ in line.coords]
            level = tags.get("layer", "0")
            if level == "0" and tags.get("bridge") not in (None, "no"):
                level = "bridge"
            if level == "0" and tags.get("tunnel") not in (None, "no"):
                level = "tunnel"
            vertices = [
                (*coord, "0" if index in (0, len(coords) - 1) else level)
                for index, coord in enumerate(coords)
            ]
            shelter = shelter_state(tags)
            for start, end in zip(vertices, vertices[1:]):
                length = hypot(start[0] - end[0], start[1] - end[1])
                if length <= 0:
                    continue
                existing = graph.get_edge_data(start, end)
                state = "uncertain" if existing and existing["shelter"] != shelter else shelter
                graph.add_edge(start, end, length=length, shelter=state)
    return graph


def split_edge(start, end, cells, tree):
    """Return lengths by cell, assigning shared-edge geometry once in cell order."""
    segment = LineString((start[:2], end[:2]))
    remaining = segment
    lengths = []
    for index in sorted(int(idx) for idx in tree.query(segment, predicate="intersects")):
        polygon = cells[index][0]
        length = remaining.intersection(polygon).length
        if length > 0:
            lengths.append((index, length))
            remaining = remaining.difference(polygon)
    outside = max(0, segment.length - sum(length for _, length in lengths))
    return lengths, outside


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


def destination_weights(candidates, decay, *, exponent=DISTANCE_DECAY_EXPONENT):
    weights = [
        capacity / (1 + distance / decay) ** exponent for distance, _, capacity in candidates
    ]
    return weights, fsum(weights)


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


def allocate(
    cells,
    daily_departures,
    graph,
    destinations,
    *,
    max_destinations=DESTINATION_LIMIT,
    capture=None,
    capture_origin=None,
):
    """Apply the legacy spatial accounting to assignments from the shared D0 search."""
    tree = STRtree([polygon for polygon, _, _ in cells])

    @lru_cache(maxsize=150_000)
    def edge_cells(start, end):
        return split_edge(start, end, cells, tree)

    def path_parts(origin, destination, previous):
        counts = Counter()
        covered = outside = uncertain = 0.0
        while destination != origin:
            start = previous[destination]
            edge = graph[start][destination]
            if edge["shelter"] == "covered":
                covered += edge["length"]
            elif edge["shelter"] == "uncertain":
                uncertain += edge["length"]
            else:
                intersections, beyond = edge_cells(*sorted((start, destination)))
                outside += beyond
                for index, length in intersections:
                    counts[index] += length
            destination = start
        return counts, covered, outside, uncertain

    totals = {
        decay: ([0.0] * len(cells), Counter()) for decay in (DISTANCE_DECAY_M, ALTERNATE_DECAY_M)
    }

    def visit_origin(origin, candidates, previous, departures):
        routes = [path_parts(origin, node, previous) for _, node, _ in candidates]
        for decay, (per_cell, ledger) in totals.items():
            weights, weight_sum = destination_weights(candidates, decay)
            for (distance, _, _), (
                placements,
                covered,
                outside,
                uncertain,
            ), weight in zip(candidates, routes, weights, strict=True):
                per_metre = departures * weight / (weight_sum * distance)
                ledger["covered"] += covered * per_metre
                ledger["outside_region"] += outside * per_metre
                ledger["unallocated"] += uncertain * per_metre
                for index, length in placements.items():
                    per_cell[index] += length * per_metre

    unavailable, diagnostics, _, _ = assign_walking_paths(
        cells,
        daily_departures,
        graph,
        destinations,
        max_destinations=max_destinations,
        capture=capture,
        capture_origin=capture_origin,
        visit_origin=visit_origin,
        tree=tree,
    )
    budget = fsum(daily_departures)
    results = {}
    for decay, (per_cell, ledger) in totals.items():
        ledger["budget"] = budget
        ledger["unallocated"] += fsum(
            diagnostics["unresolved_origin_daily_departures"].values()
        ) + fsum(per_cell[i] for i in unavailable)
        for index in unavailable:
            per_cell[index] = None
        ledger["outdoor_in_region"] = fsum(value for value in per_cell if value is not None)
        if not isclose(
            budget,
            fsum(
                ledger[name]
                for name in ("outdoor_in_region", "covered", "outside_region", "unallocated")
            ),
            abs_tol=1e-7,
        ):
            raise ValueError("Spatial walking budget does not reconcile.")
        results[decay] = (per_cell, dict(ledger))

    return results, unavailable, diagnostics


def _intersected_cells(tree, segments):
    if not segments:
        return set()
    return set(tree.query(linestrings(segments), predicate="intersects")[1].tolist())
