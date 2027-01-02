"""Prepare server-owned flight graphs for a local research planning job."""

from contextlib import closing
from time import perf_counter
from zoneinfo import ZoneInfo

from uas_planner.acquisition.study import inspect_study
from uas_planner.core.geodata import checksum, read_json, signature
from uas_planner.core.regional import TerrainSupport, validate_scenario
from uas_planner.flight.flight_exposure import screen_flight_graph
from uas_planner.flight.flight_interval import (
    REQUEST_SECONDS,
    admissible_duration,
    mission_interval,
    stored_rational,
    utc_instant,
)
from uas_planner.flight.full_horizon_graph import build_full_horizon_graph
from uas_planner.flight.pedestrian_routing import PedestrianRouteCost
from uas_planner.pedestrian.exposure.mit import WINDOWS
from uas_planner.planning.inputs import VERSION
from uas_planner.storage.artifacts import index_bundle
from uas_planner.storage.flight_graph_bundle import (
    COLLECTION,
    FULL_HORIZON,
    load_flight_artifact,
    physical_graph,
    publish_exposure_screen,
    publish_full_horizon_graph,
)
from uas_planner.storage.logbook import code_version


def assessment_horizon(domain, mission, distance_budget):
    scenario = mission["scenario"]
    if "mission_end" in scenario:
        raise ValueError("Supply the departure and distance budget for graph assessment.")
    if (
        domain.terrain_directory is None
        or not (domain.terrain_directory / "terrain.json").is_file()
    ):
        raise ValueError("A saved terrain dataset is required to build the flight graph.")
    duration = admissible_duration(scenario, maximum_distance_m=distance_budget)
    if not 0 < duration <= 86_400:
        raise ValueError("The flight graph requires a positive horizon of at most 24 hours.")
    interval = mission_interval(scenario, duration)
    validate_scenario({**scenario, **interval})
    berlin = ZoneInfo("Europe/Berlin")
    start = utc_instant(interval["mission_start"]).astimezone(berlin)
    end = utc_instant(interval["mission_end"]).astimezone(berlin)
    if start.utcoffset() != end.utcoffset():
        raise ValueError("Prospective arrival-aware search does not support a DST transition.")
    clock = stored_rational(start.hour * 3600 + start.minute * 60 + start.second)
    clock += stored_rational(start.microsecond) / 1_000_000
    windows = [
        window
        for window, (lo, hi) in WINDOWS.items()
        if any(
            lo * 60 + offset <= clock + duration and clock < hi * 60 + offset
            for offset in (-86_400, 0, 86_400)
        )
    ]
    return interval, windows


def _indexed_graph(directory, key):
    index = directory / "index" / f"{key}.json"
    if not index.is_file():
        return None
    version = read_json(index)["version"]
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("Invalid local flight graph index.")
    artifact = load_flight_artifact(directory / version, expected_version=version)
    if artifact.scope != FULL_HORIZON or artifact.manifest["schema_version"] != 3:
        raise ValueError("The local flight graph index must reference a schema 3 assessment.")
    return artifact


def _physical_key(domain, mission, distance_budget):
    return signature(
        {
            "implementation": code_version(),
            "study": checksum(domain.directory / "study.json"),
            "terrain": checksum(domain.terrain_directory / "terrain.json"),
            "flight": {
                name: mission.get(name)
                for name in (
                    "scenario",
                    "start_id",
                    "end_id",
                    "start_coordinate",
                    "end_coordinate",
                    "planning_mode",
                    "cell_m",
                )
            },
            "distance_budget_m": str(stored_rational(distance_budget)),
        }
    )


def _screen_key(physical, exposure_version, windows):
    return signature([physical.manifest["version"], exposure_version, windows])


def graph_preparation_action(logbook, domain, mission, distance_budget, exposure_version, windows):
    directory = logbook / "regional-planning-graphs" / "artifacts" / COLLECTION
    physical = _indexed_graph(directory, _physical_key(domain, mission, distance_budget))
    if physical is None or physical.manifest["graph_status"] != "ready":
        return "prepare"
    if exposure_version and _indexed_graph(
        directory, _screen_key(physical, exposure_version, windows)
    ):
        return "reuse"
    return "screen"


def prepare_mission_graph(logbook, domain, mission, distance_budget, exposure, stage):
    """Build/verify A2 and its E screen, persisting each checkpoint before search."""
    _, windows = assessment_horizon(domain, mission, distance_budget)
    # Keep the web worker's cache independent of imported graphs and experiment artifacts.
    workspace = logbook / "regional-planning-graphs"
    directory = workspace / "artifacts" / COLLECTION
    key = _physical_key(domain, mission, distance_budget)
    stage("A2", "running")
    physical = _indexed_graph(directory, key)
    reused = physical is not None
    if reused:
        inspect_study(domain.directory)
        with closing(TerrainSupport(domain.terrain_directory)):
            pass
    else:
        evaluated = build_full_horizon_graph(
            domain.directory,
            mission["scenario"],
            mission["start_id"],
            mission["end_id"],
            planning_mode=mission["planning_mode"],
            cell_m=mission["cell_m"],
            terrain_directory=domain.terrain_directory,
            start_coordinate=mission.get("start_coordinate"),
            end_coordinate=mission.get("end_coordinate"),
            maximum_distance_m=stored_rational(distance_budget),
        )
        path = publish_full_horizon_graph(workspace, evaluated)
        physical = load_flight_artifact(path, expected_version=path.name)
        index_bundle(directory, key, path.name)
    if _physical_key(domain, mission, distance_budget) != key:
        raise ValueError("Flight inputs changed during graph assessment.")
    status = physical.manifest["graph_status"]
    if status != "ready":
        raise ValueError(f"Flight graph assessment: {status.replace('_', ' ')}.")
    stage("A2", "reused" if reused else "complete", physical.manifest["version"])

    stage("screen", "running")
    screen_key = _screen_key(physical, exposure.manifest["version"], windows)
    screened = _indexed_graph(directory, screen_key)
    reused = screened is not None
    if not reused:
        scorers = {
            window: PedestrianRouteCost(
                domain.directory,
                window,
                mission["scenario"].get("clearance_m", 0),
                exposure_bundle=exposure,
            )
            for window in windows
        }
        screen = screen_flight_graph(
            physical_graph(physical), scorers, deadline=perf_counter() + REQUEST_SECONDS
        )
        path = publish_exposure_screen(workspace, physical, screen)
        screened = load_flight_artifact(path, expected_version=path.name)
        index_bundle(directory, screen_key, path.name)
    receipt = screened.receipt["exposure"]
    if (
        screened.manifest["mission"] != physical.manifest["mission"]
        or {name: value for name, value in screened.receipt.items() if name != "exposure"}
        != {name: value for name, value in physical.receipt.items() if name != "exposure"}
        or not receipt
        or {
            (row["window"]["id"], row["artifact_version"])
            for row in receipt["scorer_provenance"].values()
        }
        != {(window, exposure.manifest["version"]) for window in windows}
    ):
        raise ValueError(
            "The stored graph screen differs from the requested mission and E windows."
        )
    stage("screen", "reused" if reused else "complete", screened.manifest["version"])
    return screened
