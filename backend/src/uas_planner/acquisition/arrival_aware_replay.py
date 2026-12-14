"""Replay a frozen flight graph with the arrival-aware Pareto solvers."""

from datetime import datetime
from fractions import Fraction
from zoneinfo import ZoneInfo

import pyarrow.parquet as pq
from pyproj import Transformer
from shapely import STRtree, from_wkb
from shapely.ops import transform

from uas_planner.acquisition.pedestrian_exposure import CELL_FILE, EXPOSURE_FILE, load_exposure
from uas_planner.core.geodata import checksum, read_json, safe_file, signature
from uas_planner.core.mid_profiles import WINDOWS
from uas_planner.legacy.yao_o.arrival_aware import Arc
from uas_planner.legacy.yao_o.monotone_arrival_aware import MissionContract, search
from uas_planner.legacy.yao_o.route_exposure import ordered_pieces


def _read_graph_table(directory, manifest, name):
    path = safe_file(directory, name)
    if checksum(path) != manifest["files"][name]["sha256"]:
        raise ValueError(f"Flight graph checksum mismatch: {name}.")
    return pq.read_table(path).to_pylist()


def solve_saved_graph(
    graph_directory,
    exposure_directory,
    departure,
    speed_m_s,
    distance_budget_m,
    *,
    label_limit=None,
    method="monotone",
):
    """Return a distance–exposure front for routes on the saved, fixed graph."""
    manifest = read_json(safe_file(graph_directory, "manifest.json"))
    if (
        manifest.get("type") != "flight_graph"
        or manifest.get("schema_version") != 1
        or manifest.get("version")
        != signature({k: v for k, v in manifest.items() if k != "version"})
    ):
        raise ValueError("Invalid frozen flight graph manifest.")
    study = (manifest.get("exposure_model") or {}).get("study_sha256")
    bundle = load_exposure(exposure_directory, study_sha256=study)
    instant = datetime.fromisoformat(departure)
    if instant.utcoffset() is None:
        raise ValueError("Departure must include a UTC offset.")
    local = instant.astimezone(ZoneInfo(bundle.manifest["provenance"]["timezone"]))
    clock = Fraction((local.hour * 60 + local.minute) * 60 + local.second)
    clock += Fraction(local.microsecond, 1_000_000)
    speed = Fraction(str(speed_m_s))
    budget = Fraction(str(distance_budget_m))
    if speed <= 0 or budget < 0 or label_limit is not None and label_limit < 1:
        raise ValueError(
            "Require positive speed, nonnegative distance budget and a positive label limit."
        )

    nodes = _read_graph_table(graph_directory, manifest, "flight_nodes.parquet")
    edges = _read_graph_table(graph_directory, manifest, "flight_edges.parquet")
    graph = {row["node_id"]: [] for row in nodes}
    (source,) = (row["node_id"] for row in nodes if row["is_start"])
    (target,) = (row["node_id"] for row in nodes if row["is_end"])
    cells = bundle.parquet(CELL_FILE).read(columns=["cell_id", "geometry"]).to_pylist()
    tree = STRtree([from_wkb(cell["geometry"]) for cell in cells])
    ids = [cell["cell_id"] for cell in cells]
    projection = Transformer.from_crs(
        manifest["edge_geometry_crs"], bundle.manifest["provenance"]["crs"], always_xy=True
    )
    arcs = {}
    for row in edges:
        if not row["feasible"]:
            continue
        line = transform(projection.transform, from_wkb(row["geometry"]))
        pieces = ordered_pieces(line, tree, ids, [True] * len(ids))
        if not pieces or any(piece.status != "known" for piece in pieces):
            raise ValueError(f"Edge {row['edge_id']} lacks unambiguous E grid coverage.")
        # Convert cumulative offsets first, so rational piece lengths telescope.
        ordered = tuple(
            (piece.cell_id, Fraction(str(piece.end_m)) - Fraction(str(piece.start_m)))
            for piece in pieces
        )
        u, v = row["from_node"], row["to_node"]
        directions = [(u, v, ordered)]
        if row["direction"] == "both":
            directions.append((v, u, ordered[::-1]))
        elif row["direction"] != "forward":
            raise ValueError(f"Unsupported edge direction: {row['direction']}.")
        for tail, head, slices in directions:
            name = str(len(arcs))
            arc = Arc(name, tail, head, slices)
            graph[tail].append(arc)
            arcs[name] = arc

    density = {}
    used_cells = {cell for arc in arcs.values() for cell, _ in arc.pieces}
    for row in (
        bundle.parquet(EXPOSURE_FILE)
        .read(columns=["cell_id", "window_id", "density_people_km2"])
        .to_pylist()
    ):
        value = row["density_people_km2"]
        if value is not None and row["cell_id"] in used_cells:
            density.setdefault(row["cell_id"], {})[row["window_id"]] = Fraction(str(value))
    arguments = (graph, source, target, clock, speed, WINDOWS, density, budget)
    if method == "monotone":
        front, stats = search(
            *arguments, contract=MissionContract(True, True, True), label_limit=label_limit
        )
    elif method == "reference":
        # Use the same input gate while disabling the monotone shortcut.
        front, stats = search(*arguments, label_limit=label_limit)
    else:
        raise ValueError(f"Unknown arrival-aware method: {method}.")
    return {
        "graph_version": manifest["version"],
        "exposure_version": bundle.manifest["version"],
        "departure": local.isoformat(),
        "speed_m_s": float(speed),
        "distance_budget_m": float(budget),
        "complete": stats["queue_exhausted"],
        "statistics": stats,
        "routes": [
            {
                "nodes": [source, *(arcs[name].head for name in path)],
                "distance_m": float(distance),
                "exposure_people_m_per_km2": float(exposure),
                "exact_objectives": [str(distance), str(exposure)],
            }
            for (distance, exposure), path in sorted(front.items())
        ],
    }
