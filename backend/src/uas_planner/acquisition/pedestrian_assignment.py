"""Run destination choice independently of the exposure calculation."""

from dataclasses import dataclass
from math import fsum, isclose
from os import environ
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from uas_planner.acquisition.pedestrian_artifacts import (
    ORIGIN_ALLOCATIONS,
    PATHS,
    SEGMENTS,
    checked_segments,
    walking_origin_rows,
)
from uas_planner.acquisition.pedestrian_demand import CRS, GRID, demand_grid_key, load_demand
from uas_planner.acquisition.pedestrian_network import study_osm
from uas_planner.core.geodata import checksum, read_json, safe_file, signature
from uas_planner.core.pedestrian_exposure import (
    CANDIDATE_SELECTION_STRATEGY,
    DESTINATION_ATTRACTIVENESS_RULE,
    DESTINATION_LIMIT,
    DISTANCE_DECAY_EXPONENT,
    DISTANCE_DECAY_M,
    SNAP_LIMIT_M,
    WALK_LIMIT_M,
    assign_walking_paths,
    validate_destination_limit,
)
from uas_planner.storage.artifacts import (
    ParquetRows,
    publish_bundle,
    staging_directory,
    with_model_provenance,
    write_rows,
)
from uas_planner.storage.logbook import data_root
from uas_planner.storage.provenance import bundle_evidence, read_manifest

COLLECTION = "pedestrian-assignment"
PATH_FILE = "walking_paths.parquet"
SEGMENT_FILE = "walking_segments.parquet"
ORIGIN_FILE = "walking_origin_allocations.parquet"
UNASSIGNED_FILE = "walking_unassigned_demand.parquet"
COVERAGE_FILE = "walking_coverage.parquet"
WEIGHTS_FILE = "walking_path_weights.parquet"
WEIGHTS = pa.schema([("path_id", pa.string()), ("selection_weight", pa.float64())])
DESTINATION_SCORES_FILE = "destination_scores.parquet"
DESTINATION_SCORES = pa.schema(
    [("destination_id", pa.string()), ("destination_attractiveness", pa.float64())]
)
FLOAT_SCORE_PATHS = PATHS.set(
    PATHS.get_field_index("destination_attractiveness"), DESTINATION_SCORES.field(1)
)
UNASSIGNED = pa.schema(
    [("cell_id", pa.string()), ("reason", pa.string()), ("daily_trips", pa.float64())]
)
COVERAGE = GRID.append(pa.field("uncertain_path_shelter", pa.bool_())).append(
    pa.field("baseline_coverage_reason", pa.string())
)
_SCHEMAS = {
    PATH_FILE: PATHS,
    SEGMENT_FILE: SEGMENTS,
    ORIGIN_FILE: ORIGIN_ALLOCATIONS,
    UNASSIGNED_FILE: UNASSIGNED,
    COVERAGE_FILE: COVERAGE,
}
_MODELS = {"D0": (1, assign_walking_paths)}


@dataclass(frozen=True)
class DestinationAssignment:
    provenance: dict
    diagnostics: dict
    assigned_daily_trips: float
    origins: list
    unassigned: list
    coverage: list
    paths: list | None
    segments: list | None
    path_count: int
    segment_count: int


@dataclass(frozen=True)
class SavedDestinationAssignment:
    directory: Path
    manifest: dict

    def parquet(self, name):
        """Open a verified table for batch replay."""
        if name not in assignment_schemas(self.manifest):
            raise ValueError(f"Unknown pedestrian assignment table: {name}.")
        return pq.ParquetFile(safe_file(self.directory, name))


def _destination_model(model):
    try:
        return _MODELS[model]
    except KeyError as exc:
        available = ", ".join(sorted(_MODELS))
        raise ValueError(
            f"Unsupported pedestrian destination model: {model}. Available: {available}."
        ) from exc


def _provenance(demand, model, max_destinations, source):
    version, _ = _destination_model(model)
    validate_destination_limit(max_destinations)
    upstream = demand.provenance
    return {
        "stage": "D",
        "model_history": [
            *upstream["model_history"],
            {
                "stage": "D",
                "model": model,
                "implementation_version": version,
                "parameters": {
                    "max_destinations": max_destinations,
                    "walk_limit_m": WALK_LIMIT_M,
                    "snap_limit_m": SNAP_LIMIT_M,
                    "distance_decay_m": DISTANCE_DECAY_M,
                    "distance_decay_exponent": DISTANCE_DECAY_EXPONENT,
                    "candidate_selection_strategy": CANDIDATE_SELECTION_STRATEGY,
                    "destination_attractiveness_rule": DESTINATION_ATTRACTIVENESS_RULE,
                },
            },
        ],
        "upstream": {"H": {"artifact_version": demand.artifact_version, "provenance": upstream}},
        "study_sha256": upstream["study_sha256"],
        "grid_key": upstream.get("grid_key") or demand_grid_key(demand.cells),
        "crs": CRS,
        "demand_unit": "trips/day",
        "distance_unit": "m",
        "geometry_encoding": "WKB",
        "source": source,
    }


def _run_assignment(demand, destinations, graph, provenance, capture):
    selected = provenance["model_history"][-1]
    _, assign = _destination_model(selected["model"])
    origin_ids = {}
    assigned = []
    paths, segments = ([], []) if capture is None else (None, None)
    segment_count = 0

    def capture_path(path, pieces):
        assigned.append(path["daily_trips"])
        if paths is not None:
            paths.append(path)

        def validated_pieces():
            nonlocal segment_count
            for piece in checked_segments(path, pieces):
                segment_count += 1
                yield piece

        if segments is None:
            capture(path, validated_pieces())
        else:
            segments.extend(validated_pieces())

    unavailable, diagnostics, missed, uncertain_cells = assign(
        demand.cells,
        demand.departures,
        graph,
        destinations,
        max_destinations=selected["parameters"]["max_destinations"],
        capture=capture_path,
        capture_origin=origin_ids.__setitem__,
    )
    unassigned = [
        {"cell_id": demand.cells[index][1], "reason": reason, "daily_trips": trips}
        for index, (reason, trips) in sorted(missed.items())
    ]
    assigned_total = fsum(assigned)
    if not isclose(
        fsum(demand.departures),
        assigned_total + fsum(row["daily_trips"] for row in unassigned),
        abs_tol=1e-7,
    ):
        raise ValueError("Destination assignment does not reconcile with daily walking demand.")
    coverage = [
        {
            "cell_id": cell_id,
            "geometry": polygon.wkb,
            "area_m2": polygon.area,
            "population": population,
            "uncertain_path_shelter": index in uncertain_cells,
            "baseline_coverage_reason": unavailable.get(index),
        }
        for index, (polygon, cell_id, population) in enumerate(demand.cells)
    ]
    return DestinationAssignment(
        provenance,
        diagnostics,
        assigned_total,
        list(walking_origin_rows(demand.shares, origin_ids)),
        unassigned,
        coverage,
        paths,
        segments,
        len(assigned),
        segment_count,
    )


def assign_destinations(
    demand, destinations, walking_network, *, model="D0", max_destinations=DESTINATION_LIMIT
):
    """Run a destination model in memory on a prepared H result."""
    destinations = list(destinations)
    source = {
        "input": "in_memory",
        "sha256": {
            "walking_network": signature(
                [
                    (
                        node,
                        [
                            (other, edge["length"], edge["shelter"])
                            for other, edge in adjacent.items()
                        ],
                    )
                    for node, adjacent in walking_network.adjacency()
                ]
            ),
            "destinations": signature([(shape.wkb_hex, uses) for shape, uses in destinations]),
        },
    }
    provenance = _provenance(demand, model, max_destinations, source)
    return _run_assignment(demand, destinations, walking_network, provenance, None)


def prepare_assignment(
    directory,
    demand_bundle,
    *,
    legacy_walking_network=False,
    model="D0",
    max_destinations=DESTINATION_LIMIT,
    progress=print,
):
    """Explicit historical undirected assignment from H and saved OSM."""
    if legacy_walking_network is not True:
        raise ValueError("Historical assignment requires legacy_walking_network=True.")
    _destination_model(model)
    validate_destination_limit(max_destinations)
    directory = Path(directory).resolve()
    study = safe_file(directory, "study.json")
    study_sha256 = checksum(study)
    demand = load_demand(demand_bundle, study_sha256=study_sha256)
    progress("Reading saved OSM roads and destinations.")
    graph, destinations, source = study_osm(directory, read_json(study))
    if not graph or not destinations:
        raise ValueError(
            "The saved OSM sources yielded no usable pedestrian network or destinations."
        )
    provenance = _provenance(demand, model, max_destinations, source)
    root = data_root(environ.get("UAS_DATA_DIR") or directory.parent)
    with staging_directory(root / ".logbuch", COLLECTION) as stage:

        def schema(name):
            return with_model_provenance(_SCHEMAS[name], provenance)

        progress(f"Assigning walking destinations on {graph.number_of_edges():,} mapped edges.")
        with (
            ParquetRows(stage / PATH_FILE, schema(PATH_FILE)) as paths,
            ParquetRows(stage / SEGMENT_FILE, schema(SEGMENT_FILE)) as segments,
        ):

            def capture(path, pieces):
                paths.append(path)
                for piece in pieces:
                    segments.append(piece)

            result = _run_assignment(demand, destinations, graph, provenance, capture)
        for name, rows in (
            (ORIGIN_FILE, result.origins),
            (UNASSIGNED_FILE, result.unassigned),
            (COVERAGE_FILE, result.coverage),
        ):
            write_rows(stage / name, schema(name), rows)
        if checksum(study) != study_sha256:
            raise ValueError("Study changed during destination assignment.")
        descriptor = {
            "type": COLLECTION,
            "provenance": provenance,
            "diagnostics": result.diagnostics,
            "daily_walking_departures": fsum(demand.departures),
            "assigned_daily_trips": result.assigned_daily_trips,
            "unassigned_daily_trips": fsum(row["daily_trips"] for row in result.unassigned),
            "path_count": result.path_count,
            "segment_count": result.segment_count,
        }
        version = publish_bundle(stage, descriptor)
        return {
            **descriptor,
            "artifact_path": str(stage.parent / version),
            "artifact_version": version,
        }


def assignment_schemas(manifest):
    optional = {WEIGHTS_FILE: WEIGHTS, DESTINATION_SCORES_FILE: DESTINATION_SCORES}
    return {
        **_SCHEMAS,
        **(
            {PATH_FILE: FLOAT_SCORE_PATHS}
            if manifest["provenance"].get("destination_attractiveness_storage") == "float64"
            else {}
        ),
        **{name: schema for name, schema in optional.items() if name in manifest["files"]},
    }


def load_assignment(directory, *, study_sha256=None, run=None):
    """Verify a saved D result and make its tables available without H or OSM."""
    directory = Path(directory).resolve()
    manifest, manifest_sha = read_manifest(directory)
    content = {key: value for key, value in manifest.items() if key != "version"}
    if manifest.get("type") != COLLECTION or manifest.get("schema_version") != 1:
        raise ValueError("Unsupported pedestrian assignment artifact schema.")
    if manifest.get("version") != signature(content):
        raise ValueError("Pedestrian assignment manifest checksum mismatch.")
    provenance = manifest["provenance"]
    if (provenance["crs"], provenance["demand_unit"], provenance["distance_unit"]) != (
        CRS,
        "trips/day",
        "m",
    ):
        raise ValueError("Unsupported pedestrian assignment CRS or units.")
    if study_sha256 is not None and provenance["study_sha256"] != study_sha256:
        raise ValueError("Pedestrian assignment artifact belongs to a different study.")
    for name, schema in assignment_schemas(manifest).items():
        path = safe_file(directory, name)
        if checksum(path) != manifest["files"][name]["sha256"]:
            raise ValueError(f"Pedestrian assignment checksum mismatch: {name}.")
        expected = with_model_provenance(schema, provenance)
        actual = pq.read_schema(path)
        # Parquet standardizes the names of nested list elements on write.
        if not actual.equals(schema) or actual.metadata != expected.metadata:
            raise ValueError(f"Pedestrian assignment schema or provenance mismatch: {name}.")
    if run is not None or "lineage" in manifest:
        evidence = bundle_evidence("D", directory, manifest, manifest_sha)
        if run is not None:
            run.add(evidence)
    return SavedDestinationAssignment(directory, manifest)
