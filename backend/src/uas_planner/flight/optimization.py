"""Optimize a route using an explicitly selected pedestrian exposure artifact."""

from dataclasses import dataclass
from os import environ
from pathlib import Path

from uas_planner.core.geodata import checksum, safe_file, write_json
from uas_planner.core.validation import nonnegative
from uas_planner.flight.pedestrian_routing import (
    DEFAULT_DISTANCE_WEIGHT,
    DEFAULT_EXPOSURE_WEIGHT,
    EXPOSURE_FIELD,
    OBJECTIVE,
)
from uas_planner.flight.regional_routing import plan_regional_route
from uas_planner.flight.routing import route_geojson
from uas_planner.pedestrian.artifacts.exposure import SavedPedestrianExposure, load_exposure
from uas_planner.storage.artifacts import publish_bundle, staging_directory
from uas_planner.storage.logbook import data_root

COLLECTION = "pedestrian-optimization"
SOLVERS = ("astar", "dijkstra", "abitstar")
_FLIGHT_CONTROLS = {
    "cell_m",
    "planning_mode",
    "distance_weight",
    "exposure_weight",
    "time_budget_s",
    "corridor_margin_m",
    "start_coordinate",
    "end_coordinate",
    "duration_mode",
    "random_seed",
}


@dataclass(frozen=True)
class FlightDomain:
    directory: Path
    terrain_directory: Path | None = None


def _weighted_sum(exposure, domain, scenario, start_id, end_id, solver, controls):
    return plan_regional_route(
        domain.directory,
        scenario,
        start_id,
        end_id,
        terrain_directory=domain.terrain_directory,
        objective=OBJECTIVE,
        algorithm=solver,
        exposure_bundle=exposure,
        **controls,
    )


_APPROACHES = {"O0": (1, _weighted_sum)}


def optimize_routes(
    exposure, flight_domain: FlightDomain, flight_request, *, approach="O0", solver="astar"
):
    """Run a route approach from a saved E bundle, independently of H, D and E."""
    try:
        version, optimize = _APPROACHES[approach]
    except KeyError as exc:
        available = ", ".join(sorted(_APPROACHES))
        raise ValueError(
            f"Unsupported route optimization approach: {approach}. Available: {available}."
        ) from exc
    if solver not in SOLVERS:
        raise ValueError(f"Unsupported pedestrian route solver: {solver}.")
    controls = dict(flight_request)
    scenario = controls.pop("scenario")
    start_id, end_id = controls.pop("start_id"), controls.pop("end_id")
    if unknown := controls.keys() - _FLIGHT_CONTROLS:
        raise ValueError(f"Unknown pedestrian flight controls: {', '.join(sorted(unknown))}.")
    controls.setdefault("duration_mode", "automatic")
    for key, default, label in (
        ("distance_weight", DEFAULT_DISTANCE_WEIGHT, "Distance weight"),
        ("exposure_weight", DEFAULT_EXPOSURE_WEIGHT, "Exposure weight"),
    ):
        controls[key] = nonnegative(controls.get(key, default), label)
    if controls["distance_weight"] == controls["exposure_weight"] == 0:
        raise ValueError("At least one pedestrian routing weight must be positive.")
    study = safe_file(flight_domain.directory, "study.json")
    study_hash = checksum(study)
    if isinstance(exposure, SavedPedestrianExposure):
        selection = load_exposure(exposure.directory, study_sha256=study_hash)
        if selection.manifest["version"] != exposure.manifest["version"]:
            raise ValueError("The selected pedestrian exposure artifact changed before planning.")
    else:
        selection = load_exposure(exposure, study_sha256=study_hash)
    result = optimize(selection, flight_domain, scenario, start_id, end_id, solver, controls)
    if checksum(study) != study_hash:
        raise ValueError("Flight study changed during pedestrian route optimization.")

    upstream = selection.manifest["provenance"]
    result["provenance"] = {
        **result.get("provenance", {}),
        "stage": "O",
        "study_sha256": study_hash,
        "grid_key": upstream["grid_key"],
        "upstream": {
            "E": {"artifact_version": selection.manifest["version"], "provenance": upstream}
        },
        "model_history": [
            *upstream["model_history"],
            {
                "stage": "O",
                "model": approach,
                "implementation_version": version,
                "parameters": {
                    "solver": solver,
                    "requested_weights": {
                        "distance": controls["distance_weight"],
                        OBJECTIVE: controls["exposure_weight"],
                    },
                    "effective_weights": result.get("effective_weights"),
                    "duration_mode": controls["duration_mode"],
                    "controls": result.get("controls", controls),
                    "randomness": result.get("randomness"),
                },
            },
        ],
    }
    return result


def save_optimization(result, logbook_directory):
    """Publish the complete route result and portable GeoJSON with shared provenance."""
    with staging_directory(logbook_directory, COLLECTION) as stage:
        write_json(stage / "route.json", result)
        write_json(stage / "route.geojson", route_geojson(result))
        version = publish_bundle(
            stage,
            {"type": COLLECTION, "provenance": result["provenance"], "status": result["status"]},
            file_names=("route.json", "route.geojson"),
        )
        return stage.parent / version


def prepare_optimization(exposure, flight_domain, flight_request, *, approach="O0", solver="astar"):
    result = optimize_routes(
        exposure, flight_domain, flight_request, approach=approach, solver=solver
    )
    root = data_root(environ.get("UAS_DATA_DIR") or Path(flight_domain.directory).resolve().parent)
    path = save_optimization(result, root / ".logbuch")
    return {
        "artifact_path": str(path),
        "artifact_version": path.name,
        "model_history": result["provenance"]["model_history"],
        "status": result["status"],
        "length_m": result.get("length_m"),
        **(
            {"nominal_energy_wh": result["nominal_energy_wh"]}
            if "nominal_energy_wh" in result
            else {}
        ),
        EXPOSURE_FIELD: result.get(EXPOSURE_FIELD),
        "objective_cost": result.get("objective_cost"),
        "planner_ms": result.get("planner_ms"),
        "runtime_ms": result.get("runtime_ms"),
        "independent_validation": result.get("independent_validation", False),
        **({"message": result["message"]} if "message" in result else {}),
    }
