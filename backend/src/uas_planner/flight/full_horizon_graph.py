"""Build reusable regional graphs under caller-declared cruise horizons."""

import json
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
from math import hypot
from time import perf_counter

from shapely.geometry import mapping

from uas_planner.core.geodata import safe_file, signature
from uas_planner.core.grid import validate_cell_size
from uas_planner.core.regional import query_geometry, validate_scenario
from uas_planner.flight.flight_graph import (
    FlightEdge,
    FlightGraph,
    GraphPreparationTimeout,
    corridor_cells_and_edges,
    nominal_flight_parameters,
    nominal_traversal,
)
from uas_planner.flight.flight_interval import (
    REQUEST_SECONDS,
    admissible_duration,
    interval_of,
    mission_interval,
    stored_rational,
    utc_instant,
)
from uas_planner.flight.flight_solve import search_graph
from uas_planner.flight.regional_routing import RegionalPlanner


def restriction_evidence_identity(provenance):
    scenario = provenance["scenario"]
    return signature(
        {
            "study_signature": provenance["study_signature"],
            "rules": provenance["restrictions_rules_version"],
            "assessments": scenario.get("zone_assessments", {}),
            "notices": scenario.get("restriction_notices", []),
            "coverage": provenance.get("restriction_coverage"),
            "profile": scenario.get("restriction_profile"),
        }
    )


@dataclass(frozen=True)
class FullHorizonGraph:
    physical_graph: FlightGraph
    candidates: dict
    node_assessments: dict
    edge_assessments: dict
    provenance: dict
    status: str
    shortest_distance_m: float | None
    evaluation_bindings: tuple[str, ...]


def _candidate_graph(planner, endpoints, cell_m, deadline):
    cells, neighbors, count = corridor_cells_and_edges(
        planner.constraints.boundary, cell_m, None, planner.reverse, deadline
    )
    if cells is None:
        raise GraphPreparationTimeout(f"Full-horizon candidate grid preparation refused ({count}).")
    coordinates = {cell["id"]: cell["center"] for cell in cells} | endpoints
    positions = {cell["id"]: cell["center_metric"] for cell in cells} | {
        node: planner.forward(*point) for node, point in endpoints.items()
    }
    by_cell = {cell["id"]: cell for cell in cells}
    indices = {(cell["row"], cell["col"]): cell["id"] for cell in cells}
    speed, power = nominal_flight_parameters(planner.constraints.scenario)
    edges = {}
    requirements = {}

    def add(tail, head, supporting_cells=()):
        length = hypot(*(a - b for a, b in zip(positions[tail], positions[head], strict=True)))
        duration, energy = nominal_traversal(length, speed, power)
        edge = FlightEdge(tail, head, length, duration, energy)
        edges[edge.edge_id] = edge
        requirements[edge.edge_id] = (tail, head, *supporting_cells)

    for candidate in neighbors:
        tail, head = candidate["from"], candidate["to"]
        a, b = by_cell[tail], by_cell[head]
        supports = ()
        if a["row"] != b["row"] and a["col"] != b["col"]:
            supports = (
                indices.get((a["row"], b["col"])),
                indices.get((b["row"], a["col"])),
            )
        add(tail, head, supports)

    # Every nearby connector in the declared domain is a candidate.
    for endpoint in endpoints:
        x, y = positions[endpoint]
        for cell in cells:
            cx, cy = cell["center_metric"]
            if hypot(cx - x, cy - y) <= 2 * cell_m:
                add(endpoint, cell["id"])
    if endpoints["start"] == endpoints["end"]:
        add("start", "end")

    return {
        "coordinates": coordinates,
        "positions": positions,
        "cells": {cell["id"]: cell["geometry"] for cell in cells},
        "edges": edges,
        "required_nodes": requirements,
        "boundary": mapping(planner.constraints.boundary),
    }


def _assess(planner, candidates, mode, node_reports, motion_reports):
    coordinates = candidates["coordinates"]
    for node, point in coordinates.items():
        node_reports[node].append(planner.check([point], mode))
    for key, edge in candidates["edges"].items():
        motion_reports[key].append(
            planner.check([coordinates[edge.tail], coordinates[edge.head]], mode)
        )


def evaluation_identity(candidates, assessment, sources, nodes, motions):
    """Bind the producer's evaluation output to its inputs and evaluated horizon."""
    return signature(
        {
            "candidates": candidates,
            "assessment": assessment,
            "sources": sources,
            "nodes": nodes,
            "motions": motions,
        }
    )


def _physical_graph(candidates, node_reports, motion_reports):
    valid = {
        node
        for node, reports in node_reports.items()
        if all(report["state"] == "permitted" for report in reports)
    }
    eligibility = {}
    retained = []
    for key, edge in candidates["edges"].items():
        required = candidates["required_nodes"][key]
        blocked_nodes = tuple(node for node in required if node not in valid)
        reports = motion_reports[key]
        eligible = not blocked_nodes and all(report["state"] == "permitted" for report in reports)
        eligibility[key] = {
            "eligible": eligible,
            "ineligible_required_nodes": blocked_nodes,
            "motion_by_interval": tuple(reports),
        }
        if eligible:
            retained.append(edge)
    nodes = valid | {"start", "end"}
    graph = FlightGraph(
        {node: p for node, p in candidates["positions"].items() if node in nodes},
        {node: p for node, p in candidates["coordinates"].items() if node in nodes},
        tuple(retained),
        "EPSG:25832",
    )
    return graph, eligibility


def build_full_horizon_graph(
    directory,
    scenario,
    start_id,
    end_id,
    *,
    planning_mode,
    maximum_distance_m=None,
    maximum_duration_s=None,
    additional_departures=(),
    cell_m=500,
    terrain_directory=None,
    start_coordinate=None,
    end_coordinate=None,
    deadline=None,
):
    """Assess one grid across one or more missions with shared physical assumptions.

    The scenario supplies a departure. Additional departures intersect eligibility
    on the same candidate geometry. A separate call builds a departure-specific
    graph. Results describe the modeled constraints and are independent of exposure.
    """
    if "mission_end" in scenario:
        raise ValueError(
            "Supply departures and admissible limits for full-horizon graph construction."
        )
    if planning_mode not in {"strict", "conservative", "research"}:
        raise ValueError("Unknown regional planning mode.")
    cell_m = validate_cell_size(cell_m)
    request_deadline = perf_counter() + REQUEST_SECONDS
    deadline = request_deadline if deadline is None else min(deadline, request_deadline)
    duration = admissible_duration(
        scenario,
        maximum_distance_m=maximum_distance_m,
        maximum_duration_s=maximum_duration_s,
    )
    if not 0 < duration <= 86400:
        raise ValueError(
            "Full-horizon graph construction requires a positive horizon of at most 24 hours."
        )
    end_overrides = {"start": start_coordinate, "end": end_coordinate}
    departures = (scenario["mission_start"], *additional_departures)
    if len({utc_instant(departure) for departure in departures}) != len(departures):
        raise ValueError("Full-horizon departures must be distinct instants.")
    assessments = []
    evaluation_bindings = []
    candidates = None
    for departure in departures:
        config = {**deepcopy(scenario), "mission_start": departure}
        config.update(mission_interval(config, duration))
        validate_scenario(config)
        if perf_counter() >= deadline:
            raise GraphPreparationTimeout("Full-horizon graph preparation exceeded its deadline.")
        planner = RegionalPlanner(directory, config, terrain_directory=terrain_directory)
        with closing(planner.constraints.terrain):
            planner._request_deadline = deadline
            constraints = planner.constraints
            interval = interval_of(config)
            if interval_of(constraints.scenario) != interval:
                raise ValueError("Prepared constraint interval differs from the required horizon.")
            provenance = deepcopy(constraints.provenance)
            source_identity = {
                key: provenance.get(key)
                for key in ("study_signature", "terrain_signature", "restrictions_rules_version")
            }
            source_identity["study_manifest_sha256"] = None
            if (root := getattr(constraints, "root", None)) is not None:
                source_bytes = safe_file(root, "study.json").read_bytes()
                if signature(json.loads(source_bytes)) != source_identity["study_signature"]:
                    raise ValueError("Study manifest changed after constraint verification.")
                source_identity["study_manifest_sha256"] = sha256(source_bytes).hexdigest()
            if candidates is None:
                sites = {site["id"]: site for site in constraints.manifest["config"]["locations"]}
                endpoints = {}
                for node, ident in (("start", start_id), ("end", end_id)):
                    if ident not in sites:
                        raise ValueError("Select endpoints from the verified location catalog.")
                    point = end_overrides[node]
                    if point is None:
                        point = [sites[ident]["longitude"], sites[ident]["latitude"]]
                    query_geometry([point])
                    endpoints[node] = list(point)
                grid_deadline = min(perf_counter() + 30, deadline)
                candidates = _candidate_graph(planner, endpoints, cell_m, grid_deadline)
                node_reports = {node: [] for node in candidates["coordinates"]}
                motion_reports = {edge_id: [] for edge_id in candidates["edges"]}
                common_sources = source_identity
            elif (
                source_identity != common_sources
                or mapping(constraints.boundary) != candidates["boundary"]
            ):
                raise ValueError("Constraint sources or graph boundary changed across departures.")
            _assess(planner, candidates, planning_mode, node_reports, motion_reports)
            planner.ensure_deadline()
            if interval_of(constraints.scenario) != interval:
                raise ValueError("Constraint interval changed during graph assessment.")
            assessments.append(
                {
                    "required_interval": interval,
                    "planning_mode": planning_mode,
                    "assessed_interval": interval_of(constraints.scenario),
                    "constraint_provenance": provenance,
                    "restriction_evidence_identity": restriction_evidence_identity(provenance),
                }
            )

            evaluation_bindings.append(
                evaluation_identity(
                    {
                        **candidates,
                        "edges": {key: asdict(edge) for key, edge in candidates["edges"].items()},
                    },
                    assessments[-1],
                    common_sources,
                    {key: reports[-1] for key, reports in node_reports.items()},
                    {key: reports[-1] for key, reports in motion_reports.items()},
                )
            )

    graph, eligibility = _physical_graph(candidates, node_reports, motion_reports)
    search = search_graph(
        graph.positions,
        [(e.tail, e.head, e.length_m) for e in graph.edges],
        graph.source,
        graph.target,
        algorithm="dijkstra",
        max_expansions=len(graph.positions),
        exact_distance=True,
        deadline=deadline,
    )
    distance = exact_distance = None
    if search["status"] == "success":
        exact_distance = search["length_m"]
        distance = float(exact_distance)
        status = (
            "ready"
            if exact_distance <= duration * stored_rational(scenario["speed_m_s"])
            else "no_admissible_route"
        )
    elif search["status"] == "resource_limit":
        raise GraphPreparationTimeout("Connectivity verification exceeded its deadline.")
    else:
        status = "disconnected"

    provenance = {
        "assessment_scope": "fixed_graph_full_horizon",
        "duration_model": "constant_speed_cruise_only",
        "planning_mode": planning_mode,
        "speed_m_s": scenario["speed_m_s"],
        "maximum_distance_m": str(maximum_distance_m)
        if isinstance(maximum_distance_m, Fraction)
        else maximum_distance_m,
        "maximum_duration_s": str(maximum_duration_s)
        if isinstance(maximum_duration_s, Fraction)
        else maximum_duration_s,
        "shortest_distance_exact_m": str(exact_distance) if exact_distance is not None else None,
        "effective_duration_s": str(duration),
        "cell_size_m": cell_m,
        "connector_radius_m": 2 * cell_m,
        "endpoint_ids": {"start": start_id, "end": end_id},
        "endpoints": endpoints,
        "endpoint_overrides": {
            node: list(point) for node, point in end_overrides.items() if point is not None
        },
        "source_identities": common_sources,
        "assessments": assessments,
    }
    provenance["assessment_identity"] = signature(provenance)
    return FullHorizonGraph(
        graph,
        candidates,
        node_reports,
        eligibility,
        provenance,
        status,
        distance,
        tuple(evaluation_bindings),
    )
