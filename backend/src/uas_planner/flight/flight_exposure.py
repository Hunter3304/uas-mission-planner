"""Apply static exposure or risk scores to a flight graph for O0 search."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from math import fsum
from time import perf_counter

from uas_planner.core.geodata import signature
from uas_planner.flight.flight_graph import GraphPreparationTimeout
from uas_planner.flight.pedestrian_routing import CONTACT_M, EXPOSURE_FIELD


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


@dataclass(frozen=True)
class ExposureScreen:
    graph_identity: str
    scorer_provenance: dict
    edge_assessments: dict


def screen_flight_graph(graph, scorers, *, deadline=None):
    """Report support and value availability without changing the physical graph."""
    if not scorers:
        raise ValueError("Supply the required exposure scorers for common screening.")
    assessments = {}
    for edge in graph.edges:
        if deadline is not None and perf_counter() >= deadline:
            raise GraphPreparationTimeout("Graph exposure screening exceeded its deadline.")
        points = [graph.coordinates[edge.tail], graph.coordinates[edge.head]]
        by_scorer = {}
        for name, scorer in scorers.items():
            score = scorer.evaluate(points)
            pieces = tuple(scorer.coverage_pieces(*points)) if edge.length_m else ()
            uncovered = fsum(end - start for start, end, cell, _, _ in pieces if cell is None)
            if edge.length_m:
                supported = any(
                    cell is not None and end > start for start, end, cell, _, _ in pieces
                )
                full_support = supported and uncovered <= CONTACT_M
            else:
                supported = full_support = bool(score["source_ids"])
            unavailable = tuple(score["unavailable_cell_ids"])
            by_scorer[name] = {
                "geometric_support": "complete"
                if full_support
                else "partial"
                if supported
                else "none",
                "uncovered_distance_m": uncovered if edge.length_m else None,
                "values_available_on_support": not unavailable if supported else None,
                "unavailable_cell_ids": unavailable,
                "assessment": score["assessment"],
            }
        assessments[edge.edge_id] = {
            "by_scorer": by_scorer,
            "optimization_eligible": all(
                report["geometric_support"] == "complete"
                and report["values_available_on_support"]
                and report["assessment"] == "assessed"
                for report in by_scorer.values()
            ),
        }
    return ExposureScreen(
        signature(asdict(graph)),
        {name: deepcopy(scorer.provenance) for name, scorer in scorers.items()},
        assessments,
    )
