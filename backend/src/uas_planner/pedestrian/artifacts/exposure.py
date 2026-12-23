"""Read and publish versioned pedestrian exposure bundles."""

from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from uas_planner.acquisition.pedestrian_artifacts import (
    EXPOSURE,
    LEDGER,
    ORIGIN_ALLOCATIONS,
    PATHS,
    SEGMENTS,
    checked_segment_rows,
    exposure_rows,
    ledger_rows,
)
from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.pedestrian.artifacts.assignment import (
    COVERAGE,
    FLOAT_SCORE_PATHS,
    ORIGIN_FILE,
    PATH_FILE,
    SEGMENT_FILE,
    DestinationAssignment,
    SavedDestinationAssignment,
    assignment_schemas,
)
from uas_planner.pedestrian.artifacts.demand import CRS
from uas_planner.storage.artifacts import (
    publish_bundle,
    staging_directory,
    with_model_provenance,
    write_rows,
)
from uas_planner.storage.provenance import bundle_evidence, read_manifest

COLLECTION = "pedestrian-exposure"
CELL_FILE = "exposure_cells.parquet"
EXPOSURE_FILE = "exposure.parquet"
LEDGER_FILE = "walking_demand_ledger.parquet"
_SCHEMAS = {CELL_FILE: COVERAGE, EXPOSURE_FILE: EXPOSURE, LEDGER_FILE: LEDGER}
PATH_SCORE_STORAGE = "destination_attractiveness_storage"
_SCORE_COLUMN = "destination_attractiveness"
_PROFILE_FIELD = pa.field("profile_id", pa.string())
_INTEGER_STORAGE = str(PATHS.field(_SCORE_COLUMN).type)
_PATH_SCHEMAS = {_INTEGER_STORAGE: PATHS, "float64": FLOAT_SCORE_PATHS}
_PACKAGE_SCHEMAS = {
    PATH_FILE: PATHS.append(_PROFILE_FIELD),
    SEGMENT_FILE: SEGMENTS,
    ORIGIN_FILE: ORIGIN_ALLOCATIONS,
}


@dataclass(frozen=True)
class ExposureResult:
    provenance: dict
    cells: list
    windows: dict
    sensitivity: dict
    walking_minutes: dict | None
    daily_demand: float
    assigned: float
    unassigned: float
    profiled_paths: list | None = None
    assignment: DestinationAssignment | SavedDestinationAssignment | None = None


@dataclass(frozen=True)
class SavedPedestrianExposure:
    directory: Path
    manifest: dict

    @property
    def path_score_storage(self):
        return self.manifest.get(PATH_SCORE_STORAGE, _INTEGER_STORAGE)

    @property
    def unprofiled_path_schema(self):
        return _PATH_SCHEMAS[self.path_score_storage]

    def parquet(self, name):
        if name not in (_SCHEMAS | _PACKAGE_SCHEMAS) or name not in self.manifest["files"]:
            raise ValueError(f"Unknown pedestrian exposure table: {name}.")
        return pq.ParquetFile(safe_file(self.directory, name))


def assignment_rows(assignment, name, columns=None):
    if isinstance(assignment, SavedDestinationAssignment):
        return (
            row
            for batch in assignment.parquet(name).iter_batches(columns=columns)
            for row in batch.to_pylist()
        )
    return {
        SEGMENT_FILE: assignment.segments,
        ORIGIN_FILE: assignment.origins,
    }[name]


def _profiled_path_storage(result):
    assignment = result.assignment
    if isinstance(assignment, SavedDestinationAssignment):
        schema = assignment_schemas(assignment.manifest)[PATH_FILE]
        return "float64" if schema.field(_SCORE_COLUMN).type == pa.float64() else _INTEGER_STORAGE

    storage = assignment.provenance.get(PATH_SCORE_STORAGE)
    if storage == "float64":
        return storage
    if storage not in (None, _INTEGER_STORAGE):
        raise ValueError(f"Unsupported D path score storage: {storage!r}.")
    scores = (path[_SCORE_COLUMN] for path in result.profiled_paths)
    if storage is None:
        return "float64" if any(isinstance(score, float) for score in scores) else _INTEGER_STORAGE
    if any(isinstance(score, float) and not score.is_integer() for score in scores):
        raise ValueError("Fractional destination scores cannot use integer path score storage.")
    return storage


def save_exposure(result, logbook_directory, *, run=None, gaps=()):
    """Publish a versioned exposure result without activating it."""
    grid = [
        {
            "id": cell["cell_id"],
            "area_m2": cell["area_m2"],
            "coverage_reason": cell["baseline_coverage_reason"],
        }
        for cell in result.cells
    ]
    rows_by_file = {
        CELL_FILE: result.cells,
        EXPOSURE_FILE: exposure_rows(grid, result.windows),
        LEDGER_FILE: ledger_rows(
            result.windows,
            result.walking_minutes,
            demand=result.daily_demand,
            assigned=result.assigned,
            unassigned=result.unassigned,
        ),
    }
    schemas = _SCHEMAS
    path_score_storage = None
    if result.profiled_paths is not None:
        rows_by_file.update(
            {
                PATH_FILE: result.profiled_paths,
                SEGMENT_FILE: checked_segment_rows(
                    result.profiled_paths, assignment_rows(result.assignment, SEGMENT_FILE)
                ),
                ORIGIN_FILE: assignment_rows(result.assignment, ORIGIN_FILE),
            }
        )
        path_score_storage = _profiled_path_storage(result)
        schemas = (
            _SCHEMAS
            | _PACKAGE_SCHEMAS
            | {PATH_FILE: _PATH_SCHEMAS[path_score_storage].append(_PROFILE_FIELD)}
        )
    with staging_directory(logbook_directory, COLLECTION) as stage:
        for name, rows in rows_by_file.items():
            write_rows(stage / name, with_model_provenance(schemas[name], result.provenance), rows)
        if result.profiled_paths is not None and isinstance(
            result.assignment, SavedDestinationAssignment
        ):
            for name, receipt in result.assignment.manifest["files"].items():
                if checksum(safe_file(result.assignment.directory, name)) != receipt["sha256"]:
                    raise ValueError(f"D assignment changed during exposure preparation: {name}.")
        descriptor = {
            "type": COLLECTION,
            "provenance": result.provenance,
            "cell_count": len(result.cells),
            "windows": {
                key: {name: value for name, value in window.items() if name != "mean_people"}
                for key, window in result.windows.items()
            },
            "sensitivity": result.sensitivity,
        }
        if path_score_storage is not None:
            descriptor[PATH_SCORE_STORAGE] = path_score_storage
        version = (
            publish_bundle(stage, descriptor)
            if run is None
            else run.publish(stage, descriptor, settings=result.provenance, gaps=gaps)
        )
        return stage.parent / version


def load_exposure(directory, *, study_sha256=None, run=None):
    """Verify a saved E bundle without accessing upstream data or active snapshots."""
    directory = Path(directory).resolve()
    manifest, manifest_sha = read_manifest(directory)
    content = {key: value for key, value in manifest.items() if key != "version"}
    if manifest.get("type") != COLLECTION or manifest.get("schema_version") != 1:
        raise ValueError("Unsupported pedestrian exposure artifact schema.")
    if manifest.get("version") != signature(content):
        raise ValueError("Pedestrian exposure manifest checksum mismatch.")
    provenance = manifest["provenance"]
    if (provenance["crs"], provenance["density_unit"], provenance["timezone"]) != (
        CRS,
        "people/km2",
        "Europe/Berlin",
    ):
        raise ValueError("Unsupported pedestrian exposure CRS, units or timezone.")
    if study_sha256 is not None and provenance["study_sha256"] != study_sha256:
        raise ValueError("Pedestrian exposure artifact belongs to a different study.")
    schemas = (
        _SCHEMAS | _PACKAGE_SCHEMAS
        if _PACKAGE_SCHEMAS.keys() & manifest["files"].keys()
        else _SCHEMAS
    )
    saved = SavedPedestrianExposure(directory, manifest)
    storage = saved.path_score_storage
    if not isinstance(storage, str) or storage not in _PATH_SCHEMAS:
        raise ValueError(f"Unsupported E path score storage: {storage!r}.")
    if PATH_FILE in schemas:
        schemas[PATH_FILE] = saved.unprofiled_path_schema.append(_PROFILE_FIELD)
    for name, schema in schemas.items():
        path = safe_file(directory, name)
        if checksum(path) != manifest["files"][name]["sha256"]:
            raise ValueError(f"Pedestrian exposure checksum mismatch: {name}.")
        actual = pq.read_schema(path)
        expected = with_model_provenance(schema, provenance)
        # Parquet standardizes nested list element names in the walking paths.
        matches = (
            actual.equals(schema) and actual.metadata == expected.metadata
            if name == PATH_FILE
            else actual.equals(expected, check_metadata=True)
        )
        if not matches:
            raise ValueError(f"Pedestrian exposure schema or provenance mismatch: {name}.")
    if run is not None or "lineage" in manifest:
        evidence = bundle_evidence("E", directory, manifest, manifest_sha)
        if run is not None:
            run.add(evidence)
    return saved
