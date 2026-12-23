"""Schemas and verified reader for saved pedestrian destination assignments."""

from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from uas_planner.acquisition.pedestrian_artifacts import ORIGIN_ALLOCATIONS, PATHS, SEGMENTS
from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.pedestrian.artifacts.demand import CRS, GRID
from uas_planner.storage.artifacts import with_model_provenance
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
