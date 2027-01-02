"""Replay a saved D assignment or in-memory paths into an E result."""

from collections import defaultdict
from math import fsum, isclose, isfinite
from pathlib import Path

from uas_planner.acquisition.pedestrian_artifacts import (
    SEGMENT_DISTANCE_COLUMNS,
    checked_segment_rows,
)
from uas_planner.core.geodata import safe_file
from uas_planner.pedestrian.artifacts.assignment import (
    COVERAGE_FILE,
    DESTINATION_SCORES_FILE,
    PATH_FILE,
    SEGMENT_FILE,
    UNASSIGNED_FILE,
    SavedDestinationAssignment,
    load_assignment,
)
from uas_planner.pedestrian.artifacts.demand import CRS
from uas_planner.pedestrian.artifacts.exposure import (
    CELL_FILE,
    COLLECTION,
    EXPOSURE_FILE,
    LEDGER_FILE,
    PATH_SCORE_STORAGE,
    ExposureResult,
    SavedPedestrianExposure,
    assignment_rows,
    load_exposure,
    save_exposure,
)
from uas_planner.pedestrian.destinations.weights import destination_weights
from uas_planner.pedestrian.exposure.legacy_spatial import ALTERNATE_DECAY_M
from uas_planner.pedestrian.exposure.profile_package import load_profile_package
from uas_planner.pedestrian.exposure.profiles import (
    MiTTimeProfile,
    WalkingTimeProfile,
    distance_decay_sensitivity,
    exposure_windows,
    mit_timing_sensitivity,
    profile_configuration,
)
from uas_planner.storage.logbook import data_root
from uas_planner.storage.provenance import artifact_run, file_evidence

__all__ = [
    "CELL_FILE",
    "COLLECTION",
    "EXPOSURE_FILE",
    "LEDGER_FILE",
    "PATH_SCORE_STORAGE",
    "ExposureResult",
    "SavedPedestrianExposure",
    "estimate_exposure",
    "load_exposure",
    "prepare_exposure",
    "save_exposure",
]

_PATH_COLUMNS = (
    "path_id",
    "origin_id",
    "destination_id",
    "path_length_m",
    "destination_attractiveness",
    "daily_trips",
)
_SEGMENT_COLUMNS = (*SEGMENT_DISTANCE_COLUMNS, "cell_id", "shelter_status")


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
                for row in assignment_rows(assignment, DESTINATION_SCORES_FILE)
            }
        quantities.append(_alternate_trips(paths, exponent, destination_scores=scores))
    primary, *alternates = _replay_spatial(
        cells,
        paths,
        assignment_rows(assignment, SEGMENT_FILE, list(_SEGMENT_COLUMNS)),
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
        assignment_rows(assignment, SEGMENT_FILE, list(_SEGMENT_COLUMNS)),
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


def prepare_exposure(
    assignment_bundle, *, model="E0", mobility_profiles=None, profile_package=None, output_root=None
):
    root = data_root(output_root) / ".logbuch"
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
