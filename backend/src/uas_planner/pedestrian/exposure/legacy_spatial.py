"""Replay the historical A1 spatial exposure accounting."""

from collections import Counter
from functools import lru_cache
from math import fsum, isclose

from shapely import LineString, STRtree

from uas_planner.pedestrian.destinations.paths import DESTINATION_LIMIT, assign_walking_paths
from uas_planner.pedestrian.destinations.weights import DISTANCE_DECAY_M, destination_weights

ALTERNATE_DECAY_M = 750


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
