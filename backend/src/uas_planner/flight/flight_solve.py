"""Discrete graph search and its route collection result."""

from dataclasses import dataclass
from heapq import heappop, heappush
from math import hypot
from time import perf_counter

from uas_planner.core.validation import nonnegative
from uas_planner.flight.flight_interval import stored_rational

MAX_EXPANSIONS = 10002


@dataclass(frozen=True)
class RouteSolution:
    nodes: tuple[str, ...]
    length_m: float
    objective_cost: float
    pedestrian_exposure_m: float | None


@dataclass(frozen=True)
class SolveResult:
    status: str
    expanded: int
    routes: tuple[RouteSolution, ...]

    @property
    def complete(self):
        return self.status != "resource_limit"


def solve_routes(graph, scored_graph, **options) -> SolveResult:
    result = search_graph(
        graph.positions, scored_graph.edges, graph.source, graph.target, **options
    )
    routes = ()
    if result["status"] == "success":
        nodes = tuple(result["nodes"])
        exposure = scored_graph.pedestrian_exposure_m
        total_exposure = (
            sum(exposure[tuple(sorted((u, v)))] for u, v in zip(nodes, nodes[1:]))
            if exposure
            else None
        )
        routes = (
            RouteSolution(nodes, result["length_m"], result["objective_cost"], total_exposure),
        )
    return SolveResult(result["status"], result["expanded"], routes)


def search_graph(
    positions,
    edges,
    start,
    goal,
    *,
    algorithm="astar",
    max_expansions=MAX_EXPANSIONS,
    objective="distance",
    distance_weight=0.1,
    deadline=None,
    exact_distance=False,
):
    """Search to the first valid goal pop using a verified heuristic or Dijkstra."""
    if algorithm not in ("astar", "dijkstra"):
        raise ValueError("Unknown routing algorithm.")
    if objective not in ("distance", "risk"):
        raise ValueError("Unknown graph objective.")
    if exact_distance and (algorithm != "dijkstra" or objective != "distance"):
        raise ValueError("Exact physical distance requires distance-only Dijkstra.")
    zero = stored_rational(0) if exact_distance else 0.0
    scale = 1.0 if objective == "distance" else nonnegative(distance_weight, "Distance weight")
    use_heuristic = algorithm == "astar"
    adjacency = {node: [] for node in positions}
    for edge in edges:
        if len(edge) != (3 if objective == "distance" else 4) and not (
            objective == "distance" and len(edge) == 4
        ):
            raise ValueError(
                "Graph edges require endpoints, physical length and optional objective."
            )
        u, v, length = edge[:3]
        length = nonnegative(length, "Edge length")
        weight = length if objective == "distance" else nonnegative(edge[3], "Edge objective")
        displacement = hypot(positions[u][0] - positions[v][0], positions[u][1] - positions[v][1])
        if length + 1e-6 < displacement:
            raise ValueError("Edge length is shorter than its metric displacement.")
        if weight + 1e-6 < scale * length:
            raise ValueError("Edge objective is below its distance lower bound.")
        if use_heuristic and weight < scale * displacement:
            # An accepted edge can still undercut the heuristic's geometric bound.
            use_heuristic = False
        if exact_distance:
            weight = length = stored_rational(edge[2])
        adjacency[u].append((v, weight, length))
        adjacency[v].append((u, weight, length))

    def heuristic(node):
        return (
            scale
            * hypot(
                positions[node][0] - positions[goal][0], positions[node][1] - positions[goal][1]
            )
            if use_heuristic
            else zero
        )

    queue = [(heuristic(start), zero, start)]
    distances, previous, travelled, expanded = {start: zero}, {}, {start: zero}, 0
    while queue:
        _, distance, node = heappop(queue)
        if distance != distances[node]:
            continue
        if expanded >= max_expansions or deadline is not None and perf_counter() >= deadline:
            return {"status": "resource_limit", "expanded": expanded}
        expanded += 1
        if node == goal:
            path = [goal]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return {
                "status": "success",
                "nodes": path[::-1],
                "length_m": travelled[goal],
                "objective_cost": distance,
                "expanded": expanded,
            }
        for neighbor, weight, length in sorted(adjacency[node]):
            candidate = distance + weight
            if candidate < distances.get(neighbor, float("inf")):
                distances[neighbor], previous[neighbor] = candidate, node
                travelled[neighbor] = travelled[node] + length
                heappush(queue, (candidate + heuristic(neighbor), candidate, neighbor))
    return {"status": "no_path_on_grid", "expanded": expanded}
