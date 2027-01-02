"""Replay a saved flight graph with explicit mission and scoring compatibility."""

from datetime import datetime, timedelta, timezone
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
from itertools import accumulate, pairwise
from math import hypot, isclose
from zoneinfo import ZoneInfo

import pyarrow.parquet as pq
from pyproj import Transformer
from shapely import STRtree, from_wkb
from shapely.geometry import LineString
from shapely.ops import transform

from uas_planner.core.geodata import safe_file
from uas_planner.flight.flight_graph_compatibility import (
    verify_generated_graph_mission,
    verify_graph_mission,
)
from uas_planner.flight.flight_interval import stored_rational
from uas_planner.flight.route_search.arrival_aware import Arc, edge_window_slices
from uas_planner.flight.route_search.arrival_aware import search as reference_search
from uas_planner.flight.route_search.monotone_arrival_aware import (
    MissionContract,
    applicability,
    search,
)
from uas_planner.flight.route_search.route_exposure import ordered_pieces
from uas_planner.pedestrian.artifacts.exposure import CELL_FILE, EXPOSURE_FILE, load_exposure
from uas_planner.pedestrian.exposure.mit import WINDOWS
from uas_planner.storage.flight_graph_bundle import SEARCH_SNAPSHOT, load_flight_artifact


def _exposure_rows(bundle, name, columns):
    payload = safe_file(bundle.directory, name).read_bytes()
    if sha256(payload).hexdigest() != bundle.manifest["files"][name]["sha256"]:
        raise ValueError(f"Exposure payload checksum mismatch: {name}.")
    return pq.read_table(BytesIO(payload), columns=columns).to_pylist()


def _graph_geometry(artifact):
    manifest = artifact.manifest
    if artifact.scope == SEARCH_SNAPSHOT:
        nodes = pq.read_table(BytesIO(artifact.payloads["flight_nodes.parquet"])).to_pylist()
        edges = pq.read_table(BytesIO(artifact.payloads["flight_edges.parquet"])).to_pylist()
        (source,) = (row["node_id"] for row in nodes if row["is_start"])
        (target,) = (row["node_id"] for row in nodes if row["is_end"])
        rows = (
            (
                row["edge_id"],
                row["from_node"],
                row["to_node"],
                row["direction"],
                from_wkb(row["geometry"]),
                None,
            )
            for row in edges
            if row["feasible"]
        )
        return (
            {row["node_id"]: [] for row in nodes},
            source,
            target,
            manifest["edge_geometry_crs"],
            rows,
        )

    receipt = artifact.receipt
    if receipt["exposure"] is None:
        raise ValueError("Prospective search requires a recorded exposure screen.")
    positions = receipt["candidates"]["positions"]
    rows = (
        (
            key,
            edge["tail"],
            edge["head"],
            "both",
            LineString((positions[edge["tail"]], positions[edge["head"]])),
            edge["length_m"],
        )
        for key, edge in receipt["candidates"]["edges"].items()
        if receipt["edge_assessments"][key]["eligible"]
        and receipt["exposure"]["edge_assessments"][key]["optimization_eligible"]
    )
    return {key: [] for key in positions}, "start", "end", manifest["node_crs"], rows


def _arcs(artifact, bundle):
    graph, source, target, crs, rows = _graph_geometry(artifact)
    cells = _exposure_rows(bundle, CELL_FILE, ["cell_id", "geometry"])
    tree = STRtree([from_wkb(cell["geometry"]) for cell in cells])
    ids = [cell["cell_id"] for cell in cells]
    to_crs = Transformer.from_crs(crs, bundle.manifest["provenance"]["crs"], always_xy=True)
    arcs = {}
    lines = {}
    for key, u, v, direction, geometry, certified_length in rows:
        line = transform(to_crs.transform, geometry)
        if certified_length is not None and (
            certified_length <= 0
            or not isclose(line.length, certified_length, abs_tol=1e-6, rel_tol=1e-9)
        ):
            raise ValueError(f"Edge {key} has zero or inconsistent certified scoring length.")
        pieces = ordered_pieces(line, tree, ids, [True] * len(ids))
        if not pieces or any(piece.status != "known" for piece in pieces):
            raise ValueError(f"Edge {key} lacks unambiguous E grid coverage.")
        scale = Fraction(1)
        if certified_length is not None:
            scale = stored_rational(certified_length) / Fraction(str(pieces[-1].end_m))
        ordered = tuple(
            (piece.cell_id, scale * (Fraction(str(piece.end_m)) - Fraction(str(piece.start_m))))
            for piece in pieces
        )
        if direction == "both":
            directions = ((u, v, ordered), (v, u, ordered[::-1]))
        elif direction == "forward":
            directions = ((u, v, ordered),)
        else:
            raise ValueError(f"Unsupported edge direction: {direction}.")
        for tail, head, slices in directions:
            name = str(len(arcs))
            arc = Arc(name, tail, head, slices)
            graph[tail].append(arc)
            arcs[name] = arc
            lines[name] = (key, line if tail == u else line.reverse())
    if artifact.scope != SEARCH_SNAPSHOT:
        pending, reachable = [source], {source}
        while pending:
            for arc in graph[pending.pop()]:
                if arc.head not in reachable:
                    reachable.add(arc.head)
                    pending.append(arc.head)
        if target not in reachable:
            raise ValueError("The endpoints are disconnected after exposure screening.")
    return graph, source, target, arcs, lines


def _route_report(path, arcs, lines, clock, local, speed, density, project, *, playback=False):
    coordinates, crossings, windows = [], [], []
    points = {}
    elapsed = distance = Fraction(0)
    for name in path:
        arc = arcs[name]
        key, line = lines[name]
        length = sum((length for _, length in arc.pieces), Fraction(0))
        route_points = [project(x, y) for x, y in line.coords]
        coordinates.extend(route_points[1:] if coordinates else route_points)
        entry = clock + elapsed
        if playback:
            vertices = list(line.coords)
            offsets = list(
                accumulate(
                    (hypot(b[0] - a[0], b[1] - a[1]) for a, b in pairwise(vertices)), initial=0.0
                )
            )
            duration = float(length / speed)
            points[float(elapsed)] = route_points[0]
            if offsets[-1]:
                for offset, position in zip(offsets[1:-1], route_points[1:-1], strict=True):
                    points[float(elapsed) + duration * offset / offsets[-1]] = position
            points[float(elapsed + length / speed)] = route_points[-1]
        for cell, window, start, end in edge_window_slices(arc, entry, speed, WINDOWS):
            metres = (end - start) * speed
            exposure = metres * density[cell][window]
            if not windows or windows[-1]["window_id"] != window:
                if windows:
                    offset = (start - entry) * speed
                    point = line.interpolate(float(offset / length), normalized=True)
                    position = project(point.x, point.y)
                    if playback:
                        points[float(start - clock)] = position
                    instant = local.astimezone(timezone.utc) + timedelta(
                        seconds=float(start - clock)
                    )
                    crossings.append(
                        {
                            "at": instant.astimezone(local.tzinfo).isoformat(),
                            "edge_id": key,
                            "edge_offset_m": float(offset),
                            "route_offset_m": float(distance + offset),
                            "position": position,
                            "from_window": windows[-1]["window_id"],
                            "to_window": window,
                        }
                    )
                windows.append(
                    {
                        "window_id": window,
                        "distance_m": Fraction(0),
                        "exposure_people_m_per_km2": Fraction(0),
                    }
                )
            windows[-1]["distance_m"] += metres
            windows[-1]["exposure_people_m_per_km2"] += exposure
        elapsed += length / speed
        distance += length
    return {
        "geometry": {"type": "LineString", "coordinates": coordinates}
        if len(coordinates) >= 2
        else None,
        "window_crossings": crossings,
        **(
            {
                "playback_points": [
                    {"elapsed_s": t, "position": p} for t, p in sorted(points.items())
                ]
            }
            if playback
            else {}
        ),
        "traversed_windows": [
            {
                key: float(value) if isinstance(value, Fraction) else value
                for key, value in row.items()
            }
            for row in windows
        ],
    }


def solve_saved_graph(
    graph_directory,
    exposure_directory,
    departure,
    speed_m_s,
    distance_budget_m,
    *,
    label_limit=None,
    method="monotone",
    mode="prospective",
    duration_limit_s=None,
    expected_mission=None,
    acceptance_sha256=None,
    playback=False,
):
    """Run on a compatible full-horizon graph or explicitly reproduce a snapshot."""
    if mode not in {"prospective", "legacy"} or method not in {"monotone", "reference"}:
        raise ValueError("Unknown replay mode or arrival-aware method.")
    speed = stored_rational(speed_m_s)
    budget = stored_rational(distance_budget_m)
    if speed <= 0 or budget < 0 or label_limit is not None and label_limit < 1:
        raise ValueError(
            "Require positive speed, nonnegative distance budget and a positive label limit."
        )
    artifact = load_flight_artifact(graph_directory)
    manifest = artifact.manifest
    instant = datetime.fromisoformat(departure)
    if instant.utcoffset() is None:
        raise ValueError("Departure must include a UTC offset.")
    if mode == "legacy":
        if (
            artifact.scope != SEARCH_SNAPSHOT
            or expected_mission is not None
            or acceptance_sha256 is not None
            or duration_limit_s is not None
        ):
            raise ValueError(
                "Legacy mode requires a historical search snapshot and its original input interface."
            )
        constraint_coverage = {"verified": False, "reason": "historical_search_snapshot"}
        study = (manifest.get("exposure_model") or {}).get("study_sha256")
    else:
        constraint_coverage = verify_graph_mission(
            artifact,
            departure,
            speed,
            budget,
            duration_limit_s=duration_limit_s,
            expected=expected_mission,
            acceptance_sha256=acceptance_sha256,
        )
        study = manifest["mission"]["source_identities"]["study_manifest_sha256"]

    bundle = load_exposure(exposure_directory, study_sha256=study)
    return _search_verified_graph(
        artifact,
        bundle,
        instant,
        speed,
        budget,
        constraint_coverage,
        mode,
        method,
        label_limit,
        playback=playback,
    )


def solve_generated_graph(
    artifact, bundle, departure, speed_m_s, distance_budget_m, *, label_limit, playback=False
):
    """Run local research on a server-generated, validated and screened graph."""
    speed, budget = stored_rational(speed_m_s), stored_rational(distance_budget_m)
    if speed <= 0 or budget <= 0 or label_limit < 1:
        raise ValueError("Require positive speed, distance budget and label limit.")
    coverage = verify_generated_graph_mission(artifact, departure, speed, budget)
    study = artifact.manifest["mission"]["source_identities"]["study_manifest_sha256"]
    if bundle.manifest["provenance"]["study_sha256"] != study:
        raise ValueError("The generated graph and E bundle belong to different studies.")
    result = _search_verified_graph(
        artifact,
        bundle,
        datetime.fromisoformat(departure),
        speed,
        budget,
        coverage,
        "local_research",
        "monotone",
        label_limit,
        playback=playback,
    )
    return {**result, "independent_mission_acceptance": False}


def _search_verified_graph(
    artifact,
    bundle,
    instant,
    speed,
    budget,
    constraint_coverage,
    mode,
    method,
    label_limit,
    *,
    playback=False,
):
    manifest = artifact.manifest
    timezone = ZoneInfo(bundle.manifest["provenance"]["timezone"])
    local = instant.astimezone(timezone)
    if mode != "legacy":
        arrival = datetime.fromisoformat(constraint_coverage["required_interval"]["mission_end"])
        if local.utcoffset() != arrival.astimezone(timezone).utcoffset():
            raise ValueError("Prospective arrival-aware search does not support a DST transition.")
    clock = Fraction((local.hour * 60 + local.minute) * 60 + local.second)
    clock += Fraction(local.microsecond, 1_000_000)

    graph, source, target, arcs, lines = _arcs(artifact, bundle)
    density = {}
    used_cells = {cell for arc in arcs.values() for cell, _ in arc.pieces}
    for row in _exposure_rows(
        bundle, EXPOSURE_FILE, ["cell_id", "window_id", "density_people_km2"]
    ):
        value = row["density_people_km2"]
        if value is not None and row["cell_id"] in used_cells:
            density.setdefault(row["cell_id"], {})[row["window_id"]] = Fraction(str(value))

    contract = MissionContract(
        fixed_graph_and_constraints=constraint_coverage["verified"],
        no_waiting=True,
        upper_budget_only=True,
    )
    gate = applicability(graph, clock, speed, WINDOWS, density, budget, contract)
    if gate["invalid_cell_windows"]:
        raise ValueError("Exposure values are unavailable in the requested flight horizon.")
    if mode != "legacy":
        exposure = artifact.receipt["exposure"]
        recorded_windows = {
            entry["window"]["id"]
            for entry in exposure["scorer_provenance"].values()
            if entry["artifact_version"] == bundle.manifest["version"]
        }
        if not set(gate["active_windows"]) <= recorded_windows:
            raise ValueError(
                "Graph exposure screen does not bind this E bundle and every active window."
            )
    arguments = (graph, source, target, clock, speed, WINDOWS, density, budget)
    if method == "reference":
        front, stats = reference_search(*arguments, simple=True, label_limit=label_limit)
        stats.update(mode="reference", gate=gate)
    else:
        front, stats = search(*arguments, contract=contract, label_limit=label_limit)

    project = Transformer.from_crs(
        bundle.manifest["provenance"]["crs"], "EPSG:4326", always_xy=True
    ).transform
    return {
        "graph_version": manifest["version"],
        "exposure_version": bundle.manifest["version"],
        "departure": local.isoformat(),
        "speed_m_s": float(speed),
        "distance_budget_m": float(budget),
        "mode": mode,
        "assessment_scope": artifact.scope,
        "modeled_constraint_coverage": constraint_coverage,
        "operational_authorization": "not_established",
        "exposure_windows": gate["active_windows"],
        "complete": stats["queue_exhausted"],
        "optimizer_certified_exact_front": stats.get("certified_exact_front", False),
        "statistics": stats,
        "routes": [
            {
                "nodes": [source, *(arcs[name].head for name in path)],
                "distance_m": float(distance),
                "exposure_people_m_per_km2": float(exposure),
                "exact_objectives": [str(distance), str(exposure)],
                **_route_report(
                    path, arcs, lines, clock, local, speed, density, project, playback=playback
                ),
            }
            for (distance, exposure), path in sorted(front.items())
        ],
    }
