"""Adapt O0's assessed graph to the reference static Pareto solver."""

from math import fsum, isfinite

from uas_planner.flight.flight_solve import RouteSolution, SolveResult
from uas_planner.flight.route_search.route_optimization import label_setting


def quantize_scored_graph(graph, scored_graph, *, units_per_m):
    """Return reference adjacency and original costs for fully assessed edges."""
    if not isfinite(units_per_m) or units_per_m <= 0:
        raise ValueError("The number of integer units per metre must be positive and finite.")
    adjacency = {node: [] for node in graph.positions}
    original = {}
    for u, v, length, cost in scored_graph.edges:
        key = tuple(sorted((u, v)))
        exposure = scored_graph.pedestrian_exposure_m.get(key)
        if exposure is None or not isfinite(exposure) or exposure < 0:
            raise ValueError(f"Static Pareto requires assessed exposure for edge {key}.")
        distance_units = round(length * units_per_m)
        if distance_units <= 0:
            raise ValueError(f"Edge {key} quantizes to zero length. Increase units_per_m.")
        if key in original:
            raise ValueError(f"Static Pareto requires unique edges, got duplicate {key}.")
        exposure_units = round(exposure * units_per_m)
        adjacency[u].append((v, distance_units, exposure_units))
        adjacency[v].append((u, distance_units, exposure_units))
        original[key] = (length, cost, exposure)
    return adjacency, original


def solve_static_pareto(graph, scored_graph, *, units_per_m=1000):
    """Return the integer Pareto front with each path rescored at full precision."""
    adjacency, original = quantize_scored_graph(graph, scored_graph, units_per_m=units_per_m)
    solutions, stats = label_setting(adjacency, graph.source, graph.target)
    routes = []
    for _, nodes in sorted(solutions.items()):
        edges = [original[tuple(sorted((u, v)))] for u, v in zip(nodes, nodes[1:])]
        routes.append(
            RouteSolution(
                nodes,
                fsum(edge[0] for edge in edges),
                fsum(edge[1] for edge in edges),
                fsum(edge[2] for edge in edges),
            )
        )
    return SolveResult(
        "success" if routes else "no_path_on_grid",
        stats["expanded"],
        tuple(routes),
    )
