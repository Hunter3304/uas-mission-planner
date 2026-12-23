"""Schemas, publishing and verified reading for spatial A1 candidates."""

from math import fsum
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from uas_planner.acquisition.pedestrian_artifacts import (
    CELLS,
    ORIGIN_ALLOCATIONS,
    PATHS,
    SEGMENTS,
    WALKING_ARCS,
)
from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.pedestrian.artifacts.assignment import (
    FLOAT_SCORE_PATHS,
    ORIGIN_FILE,
    PATH_FILE,
    SEGMENT_FILE,
)
from uas_planner.pedestrian.artifacts.demand import CRS
from uas_planner.storage.artifacts import with_model_provenance
from uas_planner.storage.provenance import bundle_evidence, read_manifest
from uas_planner.storage.walking_execution import remember_source
from uas_planner.storage.walking_lineage import A1_CONTRACT, VALIDATION_FILE

remember_source(__file__)

COLLECTION = "pedestrian-candidates"
CELL_FILE = "exposure_cells.parquet"
ARC_FILE = "walking_path_arcs.parquet"
SPATIAL_PATHS = PATHS.remove(PATHS.get_field_index("daily_trips"))
FLOAT_SCORE_SPATIAL_PATHS = FLOAT_SCORE_PATHS.remove(
    FLOAT_SCORE_PATHS.get_field_index("daily_trips")
)
SPATIAL_CELLS = CELLS.append(pa.field("uncertain_path_shelter", pa.bool_()))
SCHEMAS = {
    CELL_FILE: SPATIAL_CELLS,
    ORIGIN_FILE: ORIGIN_ALLOCATIONS,
    PATH_FILE: SPATIAL_PATHS,
    SEGMENT_FILE: SEGMENTS,
}


def candidate_schemas(provenance):
    schemas = dict(SCHEMAS)
    if provenance.get("walking_network", {}).get("graph_type") == "source_id_directed_multigraph":
        schemas[ARC_FILE] = WALKING_ARCS
    if provenance.get("destination_attractiveness_storage") == "float64":
        schemas[PATH_FILE] = FLOAT_SCORE_SPATIAL_PATHS
    return schemas


def copy_parquet(source, target, schema):
    """Project and restamp a table in record batches."""
    with pq.ParquetWriter(target, schema, compression="zstd") as writer:
        for batch in source.iter_batches(columns=schema.names):
            writer.write_batch(batch.replace_schema_metadata(schema.metadata))


def publish_candidates(stage, demand, provenance, *, run, diagnostics=None, gaps=()):
    descriptor = {
        "type": COLLECTION,
        "provenance": provenance,
        "daily_walking_departures": fsum(demand.departures),
        "diagnostics": diagnostics or {},
        "path_count": pq.ParquetFile(stage / PATH_FILE).metadata.num_rows,
        "segment_count": pq.ParquetFile(stage / SEGMENT_FILE).metadata.num_rows,
    }
    settings = dict(provenance)
    settings.setdefault(
        "walking_network",
        {
            "builder": "uas_planner.core.pedestrian_exposure.walking_graph",
            "access_policy": "uas_planner.core.pedestrian_exposure.is_walkable",
            "graph_type": "undirected_coordinate_and_layer",
        },
    )
    options = {}
    if run.contract:
        descriptor["arc_count"] = pq.ParquetFile(stage / ARC_FILE).metadata.num_rows
        options = {
            "file_names": [*candidate_schemas(provenance), VALIDATION_FILE],
            "validation": {
                "check": "directed-path-and-segment-reconciliation",
                "status": "passed",
                "network_manifest_sha256": provenance["walking_network"]["manifest_sha256"],
                **{name: descriptor[name] for name in ("path_count", "segment_count", "arc_count")},
            },
        }
    version = run.publish(stage, descriptor, settings=settings, gaps=gaps, **options)
    return {**descriptor, "artifact_path": str(stage.parent / version), "artifact_version": version}


def load_candidates(directory, *, run=None):
    directory = Path(directory).resolve()
    manifest, manifest_sha = read_manifest(directory)
    content = {key: value for key, value in manifest.items() if key != "version"}
    if manifest.get("type") != COLLECTION or manifest.get("schema_version") != 1:
        raise ValueError("Unsupported spatial A1 bundle schema.")
    provenance = manifest["provenance"]
    schemas = candidate_schemas(provenance)
    inventory = set(schemas)
    if manifest.get("contract") == A1_CONTRACT:
        inventory.add(VALIDATION_FILE)
    if manifest.get("version") != signature(content) or manifest["files"].keys() != inventory:
        raise ValueError("Spatial A1 manifest checksum or table list mismatch.")
    if (provenance["crs"], provenance["distance_unit"], provenance["demand_unit"]) != (
        CRS,
        "m",
        "trips/day",
    ):
        raise ValueError("Unsupported spatial A1 CRS or units.")
    tables = {}
    for name, schema in schemas.items():
        path = safe_file(directory, name)
        if checksum(path) != manifest["files"][name]["sha256"]:
            raise ValueError(f"Spatial A1 checksum mismatch: {name}.")
        table = pq.ParquetFile(path)
        expected = with_model_provenance(schema, provenance)
        if (
            not table.schema_arrow.equals(schema)
            or table.schema_arrow.metadata != expected.metadata
        ):
            raise ValueError(f"Spatial A1 schema or provenance mismatch: {name}.")
        tables[name] = table
    if run is not None or "lineage" in manifest:
        evidence = bundle_evidence(
            "A1", directory, manifest, manifest_sha, exact=manifest.get("contract") == A1_CONTRACT
        )
        if manifest.get("contract") == A1_CONTRACT:
            evidence.verify()
        if run is not None:
            run.add(evidence)
    return manifest, tables
