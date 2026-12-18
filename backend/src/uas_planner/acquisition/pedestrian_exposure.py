"""Replay an assigned walking network into an independent E-stage artifact."""

from collections import defaultdict
from dataclasses import dataclass
from math import fsum, isclose, isfinite
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from uas_planner.acquisition.pedestrian_artifacts import (
    EXPOSURE,
    LEDGER,
    ORIGIN_ALLOCATIONS,
    PATHS,
    SEGMENT_DISTANCE_COLUMNS,
    SEGMENTS,
    checked_segment_rows,
    exposure_rows,
    ledger_rows,
)
from uas_planner.acquisition.pedestrian_assignment import (
    COVERAGE,
    COVERAGE_FILE,
    DESTINATION_SCORES_FILE,
    FLOAT_SCORE_PATHS,
    ORIGIN_FILE,
    PATH_FILE,
    SEGMENT_FILE,
    UNASSIGNED_FILE,
    DestinationAssignment,
    SavedDestinationAssignment,
    assignment_schemas,
    load_assignment,
)
from uas_planner.acquisition.pedestrian_demand import CRS
from uas_planner.acquisition.temporal_profile_package import load_profile_package
from uas_planner.core.exposure_provider import (
    MiTTimeProfile,
    WalkingTimeProfile,
    distance_decay_sensitivity,
    exposure_windows,
    mit_timing_sensitivity,
    profile_configuration,
)
from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.core.pedestrian_exposure import ALTERNATE_DECAY_M, destination_weights
from uas_planner.storage.artifacts import (
    publish_bundle,
    staging_directory,
    with_model_provenance,
    write_rows,
)
from uas_planner.storage.logbook import data_root
from uas_planner.storage.provenance import (
    artifact_run,
    bundle_evidence,
    file_evidence,
    read_manifest,
)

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
_PATH_COLUMNS = (
    "path_id",
    "origin_id",
    "destination_id",
    "path_length_m",
    "destination_attractiveness",
    "daily_trips",
)
_SEGMENT_COLUMNS = (*SEGMENT_DISTANCE_COLUMNS, "cell_id", "shelter_status")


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


def _alternate_trips(paths, exponent, *, destination_scores=None):
    grouped = defaultdict(list)
    for path in paths:
        grouped[path["origin_id"]].append(path)
    trips = {}
    for group in grouped.values():
        candidates = [
            (
                path["path_length_m"],
                path["path_id"],
                path["destination_attractiveness"]
                if destination_scores is None
                else destination_scores[path["destination_id"]],
            )
            for path in group
        ]
        weights, denominator = destination_weights(candidates, ALTERNATE_DECAY_M, exponent=exponent)
        total = fsum(path["daily_trips"] for path in group)
        for path, weight in zip(group, weights, strict=True):
            trips[path["path_id"]] = total * weight / denominator
    return trips


def _replay_spatial(cells, paths, segments, quantities, budgets, unassigned):
    rates = {}
    for path in paths:
        path_id = path["path_id"]
        length = path.get("path_length_m")
        if type(length) not in (int, float) or not isfinite(length) or length <= 0:
            raise ValueError(
                f"Walking path {path_id} needs a finite positive length for allocation."
            )
        rates[path_id] = [
            (i, trips[path_id] / length) for i, trips in enumerate(quantities) if path_id in trips
        ]
    positions = {cell["cell_id"]: i for i, cell in enumerate(cells)}
    unknown = [i for i, cell in enumerate(cells) if cell["baseline_coverage_reason"] is not None]
    totals = [
        ([0.0] * len(cells), dict.fromkeys(("covered", "outside_region", "unallocated"), 0.0))
        for _ in quantities
    ]
    for segment in checked_segment_rows(paths, segments):
        cell = segment["cell_id"]
        shelter = segment["shelter_status"]
        if shelter == "covered":
            category = "covered"
        elif shelter == "uncertain":
            category = "unallocated"
        elif shelter == "outdoor":
            category = "outside_region" if cell is None else None
        else:
            raise ValueError(f"Unsupported walking segment shelter: {shelter}.")

        for i, rate in rates[segment["path_id"]]:
            outdoor, ledger = totals[i]
            contribution = segment["segment_length_m"] * rate
            if category is None:
                outdoor[positions[cell]] += contribution
            else:
                ledger[category] += contribution

    for (outdoor, ledger), demand, missed in zip(totals, budgets, unassigned, strict=True):
        ledger["budget"] = demand
        ledger["unallocated"] += missed + fsum(outdoor[i] for i in unknown)
        for i in unknown:
            outdoor[i] = None
        ledger["outdoor_in_region"] = fsum(value for value in outdoor if value is not None)
        if not isclose(
            fsum(value for key, value in ledger.items() if key != "budget"), demand, abs_tol=1e-7
        ):
            raise ValueError("Replayed walking budget does not reconcile with the D assignment.")
    return totals


def _assignment_rows(assignment, name, columns=None):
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


def _assignment_inputs(assignment, *, full_paths=False):
    if isinstance(assignment, SavedDestinationAssignment):
        cells = assignment.parquet(COVERAGE_FILE).read().to_pylist()
        columns = None if full_paths else list(_PATH_COLUMNS)
        paths = assignment.parquet(PATH_FILE).read(columns=columns).to_pylist()
        unassigned = fsum(
            assignment.parquet(UNASSIGNED_FILE).read(columns=["daily_trips"])[0].to_pylist()
        )
        demand = assignment.manifest["daily_walking_departures"]
    else:
        cells, paths = assignment.coverage, assignment.paths
        unassigned = fsum(row["daily_trips"] for row in assignment.unassigned)
        demand = assignment.assigned_daily_trips + unassigned
    assigned = fsum(path["daily_trips"] for path in paths)
    if not isclose(demand, assigned + unassigned, abs_tol=1e-7):
        raise ValueError("Assigned and unassigned trips do not reconcile with D demand.")
    return cells, paths, demand, assigned, unassigned


def _baseline(assignment, provider, provenance):
    profile = provider.profile_for()
    cells, paths, demand, assigned, unassigned = _assignment_inputs(assignment)

    destination_model = provenance["model_history"][-2]
    exponent = (
        destination_model["parameters"]["distance_decay_exponent"]
        if destination_model["model"] == "D0"
        else None
    )
    quantities = [{path["path_id"]: path["daily_trips"] for path in paths}]
    if exponent is not None:
        scores = None
        if (
            isinstance(assignment, SavedDestinationAssignment)
            and DESTINATION_SCORES_FILE in assignment.manifest["files"]
        ):
            scores = {
                row["destination_id"]: row["destination_attractiveness"]
                for row in _assignment_rows(assignment, DESTINATION_SCORES_FILE)
            }
        quantities.append(_alternate_trips(paths, exponent, destination_scores=scores))
    primary, *alternates = _replay_spatial(
        cells,
        paths,
        _assignment_rows(assignment, SEGMENT_FILE, list(_SEGMENT_COLUMNS)),
        quantities,
        [demand] * len(quantities),
        [unassigned] * len(quantities),
    )
    outdoor, ledger = primary
    windows = exposure_windows(outdoor, ledger, profile)
    sensitivity = (
        mit_timing_sensitivity(ledger, windows) if type(provider) is MiTTimeProfile else {}
    )
    if alternates:
        sensitivity["distance_decay"] = distance_decay_sensitivity(
            outdoor, alternates[0], windows, profile.walking_minutes, ALTERNATE_DECAY_M
        )
    provenance["model_history"][-1]["parameters"]["window_profile"] = {
        "start_percentages": profile.start_percentages,
        "walking_minutes_per_trip": profile.walking_minutes,
    }
    return ExposureResult(
        provenance,
        cells,
        windows,
        sensitivity,
        profile.walking_minutes,
        demand,
        assigned,
        unassigned,
    )


def _combine_windows(groups):
    combined = {}
    for key in groups[0]:
        windows = [group[key] for group in groups]
        first = windows[0]
        combined[key] = {
            **first,
            "mean_people": [
                None if values[0] is None else fsum(values)
                for values in zip(*(window["mean_people"] for window in windows), strict=True)
            ],
            "expected_daily_walking_departures": fsum(
                window["expected_daily_walking_departures"] for window in windows
            ),
            "mean_outdoor_people_in_region": fsum(
                window["mean_outdoor_people_in_region"] for window in windows
            ),
            "ledger": {
                category: fsum(window["ledger"][category] for window in windows)
                for category in first["ledger"]
            },
        }
    return combined


def _package_exposure(assignment, package, provenance):
    cells, paths, demand, assigned, unassigned = _assignment_inputs(assignment, full_paths=True)
    if len({path["path_id"] for path in paths}) != len(paths):
        raise ValueError("Walking path IDs must be unique before assigning profiles.")
    trips_by_profile = {profile_id: {} for profile_id in package.profiles}
    profiled_paths = []
    for path in paths:
        try:
            profile_id = package.profile_id_for(path.get("path_length_m"))
        except ValueError as exc:
            raise ValueError(f"Walking path {path['path_id']}: {exc}") from exc
        trips_by_profile[profile_id][path["path_id"]] = path["daily_trips"]
        profiled_paths.append({**path, "profile_id": profile_id})

    daily_totals = [fsum(trips.values()) for trips in trips_by_profile.values()]
    missed = [0.0] * len(daily_totals)
    unassigned_minutes = None
    if package.model in {"E0", "E1"}:
        missed[0] = unassigned
        unassigned_minutes = next(iter(package.profiles.values())).walking_minutes
    budgets = [daily + extra for daily, extra in zip(daily_totals, missed, strict=True)]
    totals = _replay_spatial(
        cells,
        paths,
        _assignment_rows(assignment, SEGMENT_FILE, list(_SEGMENT_COLUMNS)),
        list(trips_by_profile.values()),
        budgets,
        missed,
    )
    # Within each group, every path has the same time weights, so distance
    # shares can be aggregated before converting the group's trips to minutes.
    windows = _combine_windows(
        [
            exposure_windows(outdoor, ledger, profile)
            for (outdoor, ledger), profile in zip(totals, package.profiles.values(), strict=True)
        ]
    )
    provenance["model_history"][-1]["parameters"].update(
        allocation_engine={"name": "segment-length-proportional", "version": 1},
        unassigned_timing="unavailable_without_path_length"
        if unassigned_minutes is None
        else "single_profile",
        profile_summary={
            profile_id: {
                "path_count": len(trips_by_profile[profile_id]),
                "daily_trips": daily,
                "start_percentages": profile.start_percentages,
                "walking_minutes_per_trip": profile.walking_minutes,
            }
            for (profile_id, profile), daily in zip(
                package.profiles.items(), daily_totals, strict=True
            )
        },
    )
    return ExposureResult(
        provenance,
        cells,
        windows,
        {},
        unassigned_minutes,
        demand,
        assigned,
        unassigned,
        profiled_paths,
        assignment,
    )


_MODELS = {"E0": 1, "E1": 1, "E2": 1}


def estimate_exposure(
    assignment,
    mobility_profiles: WalkingTimeProfile | None = None,
    *,
    model="E0",
    profile_package=None,
    run=None,
):
    """Run an E model on a verified saved D bundle or an in-memory assignment."""
    try:
        version = _MODELS[model]
    except KeyError as exc:
        available = ", ".join(sorted(_MODELS))
        raise ValueError(
            f"Unsupported pedestrian exposure model: {model}. Available: {available}."
        ) from exc
    if profile_package is not None and mobility_profiles is not None:
        raise ValueError("Supply either profile_package or mobility_profiles.")
    if profile_package is None and model != "E0":
        raise ValueError(f"{model} requires a profile package.")
    package = (
        None if profile_package is None else load_profile_package(profile_package, model=model)
    )
    if run is not None and package is not None:
        run.add(
            file_evidence(
                "temporal_profile_manifest",
                safe_file(profile_package, "manifest.json"),
                expected=package.receipt["manifest_sha256"],
            )
        )
        run.add(
            *(
                file_evidence("temporal_profile", safe_file(profile_package, name), expected=digest)
                for name, digest in package.receipt["file_sha256"].items()
            )
        )
    if isinstance(assignment, (str, Path)):
        assignment = load_assignment(assignment, run=run)
    if isinstance(assignment, SavedDestinationAssignment):
        upstream = assignment.manifest["provenance"]
        artifact_version = assignment.manifest["version"]
    else:
        upstream = assignment.provenance
        artifact_version = None
    provider = MiTTimeProfile() if mobility_profiles is None else mobility_profiles
    provenance = {
        "stage": "E",
        "model_history": [
            *upstream["model_history"],
            {
                "stage": "E",
                "model": model,
                "implementation_version": version,
                "parameters": {
                    "time_profile": (
                        profile_configuration(provider) if package is None else package.receipt
                    )
                },
            },
        ],
        "upstream": {"D": {"artifact_version": artifact_version, "provenance": upstream}},
        "study_sha256": upstream["study_sha256"],
        "grid_key": upstream["grid_key"],
        "crs": CRS,
        "density_unit": "people/km2",
        "geometry_encoding": "WKB",
        "timezone": "Europe/Berlin",
    }
    if package is not None:
        return _package_exposure(assignment, package, provenance)
    return _baseline(assignment, provider, provenance)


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
                    result.profiled_paths, _assignment_rows(result.assignment, SEGMENT_FILE)
                ),
                ORIGIN_FILE: _assignment_rows(result.assignment, ORIGIN_FILE),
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


def prepare_exposure(
    assignment_bundle, *, model="E0", mobility_profiles=None, profile_package=None
):
    root = data_root() / ".logbuch"
    with artifact_run(root, "study-pedestrian-exposure") as run:
        result = estimate_exposure(
            assignment_bundle,
            mobility_profiles,
            model=model,
            profile_package=profile_package,
            run=run,
        )
        gaps = []
        if not isinstance(assignment_bundle, (str, Path)):
            gaps.append("Assignment supplied as a preloaded object.")
        if mobility_profiles is not None and not type(mobility_profiles).__module__.startswith(
            "uas_planner."
        ):
            gaps.append("External temporal profile implementation.")
        path = save_exposure(result, root, run=run, gaps=gaps)
    return {
        "artifact_path": str(path),
        "artifact_version": path.name,
        "model_history": result.provenance["model_history"],
        "cell_count": len(result.cells),
    }
