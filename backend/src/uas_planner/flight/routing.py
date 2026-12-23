"""Deterministic distance or risk-weighted search with full metric validation."""

from copy import deepcopy
from math import cos, hypot, isfinite, pi
from time import perf_counter

from pyproj import Transformer
from shapely.geometry import LineString, Point, shape
from shapely.ops import transform

from uas_planner.core.validation import nonnegative
from uas_planner.flight.flight_exposure import score_flight_graph
from uas_planner.flight.flight_graph import GraphPreparationTimeout, build_flight_graph
from uas_planner.flight.flight_solve import MAX_EXPANSIONS, solve_routes
from uas_planner.flight.flight_solve import search_graph as search_graph

RULES_VERSION = "distance-grid-v2"
RISK_VERSION = "building-length-risk-v1"
GEOMETRY_TOLERANCE_M = 1e-7


def constraint_checker(grid, safety_distance_m=0):
    """Recheck full geometry in metres; boundary contact with obstacles is blocked."""
    if "_constraint_check" in grid:
        if safety_distance_m != grid["assumptions"]["clearance_m"]:
            raise ValueError("Regional clearance must match the prepared scenario.")
        return grid["_constraint_check"]
    forward = Transformer.from_crs(4326, grid["analysis_crs"], always_xy=True).transform
    model = grid["validation"]
    boundary = transform(forward, shape(model["boundary"]))
    obstacles = [transform(forward, shape(g)) for g in model["blocked"]]
    unknown = [transform(forward, shape(g)) for g in model.get("unresolved_regions", [])]
    clearance = nonnegative(safety_distance_m, "Safety distance")

    def check(coordinates):
        points = [forward(*p) for p in coordinates]
        geometry = (
            Point(points[0]) if len(points) == 1 or points[0] == points[-1] else LineString(points)
        )
        if clearance:
            # GEOS approximates circles with inscribed chords. Expand the radius
            # so the polygon contains the requested circular clearance envelope.
            geometry = geometry.buffer(clearance / cos(pi / 64), quad_segs=16)
        if not boundary.covers(geometry) or any(
            g.intersects(geometry) or g.distance(geometry) <= GEOMETRY_TOLERANCE_M
            for g in obstacles
        ):
            return "blocked"
        return (
            "unresolved"
            if model["unresolved"] or any(g.intersects(geometry) for g in unknown)
            else "permitted"
        )

    return check


def connect_endpoints(grid, endpoints, *, safety_distance_m=0):
    """One connector to the containing cell (stable ID tie break on boundaries)."""
    check = constraint_checker(grid, safety_distance_m)
    forward = Transformer.from_crs(4326, grid["analysis_crs"], always_xy=True).transform
    connectors = []
    for name in ("start", "end"):
        coordinate = endpoints[name]
        if (
            not isinstance(coordinate, (list, tuple))
            or len(coordinate) != 2
            or any(
                isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v)
                for v in coordinate
            )
        ):
            raise ValueError(f"Invalid {name} endpoint: expected finite longitude/latitude.")
        point = Point(coordinate)
        candidates = sorted(
            (c for c in grid["cells"] if shape(c["geometry"]).covers(point)),
            key=lambda c: c["id"],
        )
        point_state = check([coordinate])
        cell = candidates[0] if candidates else None
        state = check([coordinate, cell["center"]]) if cell else "blocked"
        if cell and cell["state"] != "permitted":
            state = cell["state"]
        a = forward(*coordinate)
        b = forward(*cell["center"]) if cell else a
        reasons = (
            list(cell["reasons"])
            if cell
            else [{"source": "bounds", "reason": "Endpoint outside grid."}]
        )
        segment = Point(a) if a == b else LineString([a, b])
        for zone in grid["validation"].get("zone_diagnostics", []):
            geometry = transform(forward, shape(zone["geometry"]))
            if geometry.intersects(segment):
                reason = {"source": zone["source"], "reason": zone["reason"]}
                if reason not in reasons:
                    reasons.append(reason)
        connectors.append(
            {
                "endpoint": name,
                "coordinate": list(coordinate),
                "cell": cell["id"] if cell else None,
                "length_m": hypot(b[0] - a[0], b[1] - a[1]),
                "state": state,
                "point_state": point_state,
                "reasons": reasons,
            }
        )
    return {**grid, "connectors": connectors}


def plan_route(
    grid,
    *,
    algorithm="astar",
    max_expansions=MAX_EXPANSIONS,
    risk_model=None,
    safety_distance_m=None,
    deadline=None,
):
    from uas_planner.storage.logbook import active_run

    if algorithm not in ("astar", "dijkstra"):
        raise ValueError("Unknown routing algorithm.")
    started = perf_counter()
    clearance = (
        (risk_model.safety_distance_m if risk_model is not None else 0)
        if safety_distance_m is None
        else nonnegative(safety_distance_m, "Safety distance")
    )
    if risk_model is not None and (
        risk_model.crs.to_string() != grid["analysis_crs"]
        or risk_model.safety_distance_m != clearance
    ):
        raise ValueError("Risk model CRS and clearance must match route configuration.")
    check = constraint_checker(grid, clearance)
    connectors = {c["endpoint"]: c for c in grid["connectors"]}
    coordinates = {c["id"]: c["center"] for c in grid["cells"]}
    coordinates.update({name: connectors[name]["coordinate"] for name in ("start", "end")})
    result = {
        "algorithm": algorithm,
        "rules_version": RULES_VERSION,
        "cell_size_m": grid["cell_size_m"],
        "analysis_crs": grid["analysis_crs"],
        "policy": grid["policy"],
        "assumptions": grid["assumptions"],
        "connectors": grid["connectors"],
        "start": coordinates["start"],
        "end": coordinates["end"],
        "geometry": None,
        "length_m": None,
        "objective": "risk" if risk_model is not None else "distance",
        "objective_cost": None,
        "risk_length_cost": None,
        "safety_distance_m": clearance,
    }
    if risk_model is not None:
        result["risk_model"] = deepcopy(risk_model.provenance)
        result["rules_version"] = risk_model.provenance.get("rules_version", RISK_VERSION)
        result["optimality"] = "Minimum weighted objective on the assessed constructed graph only."
        if hasattr(risk_model, "population_weight"):
            result["population_length_cost"] = None
    point_states = [check([coordinates[n]]) for n in ("start", "end")]
    risk_points = (
        [risk_model.evaluate([coordinates[n]]) for n in ("start", "end")]
        if risk_model is not None
        else []
    )
    if "blocked" in point_states:
        result.update(
            status="invalid_endpoint",
            message="Endpoint outside bounds or touching a modeled obstacle.",
        )
    elif (
        "unresolved" in point_states
        or any(c["state"] == "unresolved" for c in connectors.values())
        or any(p["assessment"] == "unresolved" for p in risk_points)
    ):
        result.update(
            status="unresolved_input",
            message="Coverage or constraint applicability unresolved; conservative policy prevents a validated route.",
        )
    elif coordinates["start"] == coordinates["end"]:
        result.update(
            status="success",
            length_m=0.0,
            objective_cost=0.0,
            risk_length_cost=0.0 if risk_model is not None else None,
            nodes=["start"],
            geometry={
                "type": "LineString",
                "coordinates": [coordinates["start"], coordinates["end"]],
            },
        )
        if risk_model is not None:
            if hasattr(risk_model, "population_weight"):
                result["population_length_cost"] = 0.0
            result["assessment_flags"] = {
                key: risk_points[0][key]
                for key in ("has_default", "background_assumed", "source_ids")
            }
            if hasattr(risk_model, "population_weight"):
                result["assessment_flags"]["population_source_ids"] = risk_points[0][
                    "population_source_ids"
                ]
    else:
        try:
            graph = build_flight_graph(grid, coordinates, check, deadline=deadline)
            scored = score_flight_graph(graph, risk_model, deadline=deadline)
        except GraphPreparationTimeout as exc:
            result.update(
                status="resource_limit",
                message=str(exc),
                runtime_ms=(perf_counter() - started) * 1000,
            )
            return result
        capture = active_run()
        edges, excluded, risk_unresolved = scored.edges, scored.excluded, bool(scored.excluded)
        positions = graph.positions
        solution = solve_routes(
            graph,
            scored,
            algorithm=algorithm,
            max_expansions=max_expansions,
            objective="risk" if risk_model is not None else "distance",
            distance_weight=risk_model.distance_weight if risk_model is not None else 1,
            deadline=deadline,
        )
        found = {"status": solution.status, "expanded": solution.expanded}
        if solution.routes:
            route = solution.routes[0]
            found.update(
                nodes=list(route.nodes),
                length_m=route.length_m,
                objective_cost=route.objective_cost,
            )
        result.update(found)
        if capture is not None:
            from uas_planner.storage.flight_artifacts import edge_id

            captured_grid = {**grid, "_flight_edges": graph.edges}
            for field in ("assumptions", "effective_scenario", "evidence_sources"):
                if field in captured_grid:
                    captured_grid[field] = deepcopy(captured_grid[field])
            result["graph_search_order"] = capture.searched_graph(
                (
                    positions,
                    edges,
                    excluded if hasattr(risk_model, "coverage_pieces") else [],
                    coordinates,
                    captured_grid,
                    risk_model,
                )
            )
            if found["status"] == "success":
                nodes = found["nodes"]
                result["edge_ids"] = [edge_id(u, v) for u, v in zip(nodes, nodes[1:])]
        if found["status"] == "success":
            path = [coordinates[n] for n in found["nodes"]]
            if any(check([a, b]) != "permitted" for a, b in zip(path, path[1:])):
                result.update(
                    status="computational_failure",
                    length_m=None,
                    objective_cost=None,
                    message="Final segment validation failed.",
                )
            else:
                result["geometry"] = {"type": "LineString", "coordinates": path}
                if risk_model is not None:
                    assessments = [risk_model.evaluate([a, b]) for a, b in zip(path, path[1:])]
                    if any(a["assessment"] != "assessed" for a in assessments):
                        result.update(
                            status="computational_failure",
                            geometry=None,
                            length_m=None,
                            objective_cost=None,
                            message="Final risk validation failed.",
                        )
                    else:
                        result.update(
                            length_m=sum(a["length_m"] for a in assessments),
                            risk_length_cost=sum(a["risk_length_cost"] for a in assessments),
                            objective_cost=sum(a["objective_cost"] for a in assessments),
                            assessment_flags={
                                "has_default": any(a["has_default"] for a in assessments),
                                "background_assumed": any(
                                    a["background_assumed"] for a in assessments
                                ),
                                "source_ids": sorted(
                                    {i for a in assessments for i in a["source_ids"]}
                                ),
                            },
                        )
                        if hasattr(risk_model, "population_weight"):
                            result["population_length_cost"] = sum(
                                a["population_length_cost"] for a in assessments
                            )
                            result["assessment_flags"]["population_source_ids"] = sorted(
                                {i for a in assessments for i in a["population_source_ids"]}
                            )
        elif found["status"] == "no_path_on_grid":
            if risk_unresolved or any(
                item["state"] == "unresolved"
                for item in grid["cells"] + grid["edges"] + grid["connectors"]
            ):
                result.update(
                    status="unresolved_input",
                    message="Unresolved states or connections excluded by conservative policy; no validated path available.",
                )
            else:
                result["message"] = (
                    "No path on this constructed grid; continuous-space feasibility is not established."
                )
        else:
            result["message"] = "Search resource limit reached; path existence remains unknown."
    if result["status"] == "success" and getattr(risk_model, "component_fields", ()):
        path = result["geometry"]["coordinates"]
        evaluations = [risk_model.evaluate([a, b]) for a, b in zip(path, path[1:])]
        result.update(
            {field: sum(a[field] for a in evaluations) for field in risk_model.component_fields}
        )
    result["runtime_ms"] = (perf_counter() - started) * 1000
    return result


def route_geojson(result):
    """Export own route geometry and metadata, never source polygon/raster payloads."""
    return {
        "type": "FeatureCollection",
        "metadata": {k: v for k, v in result.items() if k != "geometry"},
        "features": [
            {
                "type": "Feature",
                "geometry": result["geometry"],
                "properties": {
                    "length_m": result["length_m"],
                    "risk_length_cost": result.get("risk_length_cost"),
                    "population_length_cost": result.get("population_length_cost"),
                    **{
                        name: result.get(name)
                        for name in (
                            "building_length_cost",
                            "landuse_length_cost",
                            "highway_length_cost",
                            "fused_risk_length_cost",
                            "pedestrian_exposure_m",
                            "nominal_energy_wh",
                            "effective_weights",
                            "effective_objective",
                        )
                        if name in result
                    },
                    "objective_cost": result.get("objective_cost"),
                    "rules_version": result["rules_version"],
                },
            }
        ]
        if result["status"] == "success"
        else [],
    }


def route_context(manifest, endpoints):
    """Identical actual mission and model/source provenance for API and CLI exports."""
    return {
        **manifest,
        "config": {**manifest["config"], **endpoints},
        "connector_policy": "Containing cell only; stable ID on boundaries; no direct start-goal edge.",
        "optimality": "Shortest horizontal distance on the constructed graph only.",
        "export_scope": "Own route and provenance only; original source payloads excluded. Retain source attributions and licenses.",
    }
