"""Apply static exposure or risk scores to a flight graph for O0 search."""

from dataclasses import dataclass
from time import perf_counter

from uas_planner.core.flight_graph import GraphPreparationTimeout
from uas_planner.core.pedestrian_routing import EXPOSURE_FIELD


@dataclass(frozen=True)
class ScoredFlightGraph:
    edges: list[tuple]
    excluded: list[tuple[str, str]]
    pedestrian_exposure_m: dict[tuple[str, str], float]


def score_flight_graph(graph, scorer, *, deadline=None) -> ScoredFlightGraph:
    edges, excluded = [], []
    pedestrian_exposure_m = {}
    for edge in graph.edges:
        if deadline is not None and perf_counter() >= deadline:
            raise GraphPreparationTimeout("Graph cost preparation exceeded the search deadline.")
        u, v = edge.tail, edge.head
        if scorer is None:
            edges.append((u, v, edge.length_m))
            continue
        assessment = scorer.evaluate([graph.coordinates[u], graph.coordinates[v]])
        if assessment["assessment"] == "unresolved":
            excluded.append((u, v))
        else:
            edges.append((u, v, assessment["length_m"], assessment["objective_cost"]))
            if EXPOSURE_FIELD in assessment:
                pedestrian_exposure_m[tuple(sorted((u, v)))] = assessment[EXPOSURE_FIELD]
    return ScoredFlightGraph(edges, excluded, pedestrian_exposure_m)
