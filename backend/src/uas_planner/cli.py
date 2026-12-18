"""Command-line workflow for acquisition and network-free dataset inspection."""

import argparse
import json
import sys
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

from uas_planner import __version__
from uas_planner.core.area import BoundingBox
from uas_planner.core.pedestrian_candidates import DEFAULT_SEED, STRATEGIES
from uas_planner.core.pedestrian_exposure import DESTINATION_LIMIT, WALK_LIMIT_M
from uas_planner.storage.dataset import load_dataset, save_dataset
from uas_planner.storage.logbook import RouteLogbook, export_batch


def parser():
    result = argparse.ArgumentParser(description="Small-area OSM dataset acquisition")
    result.add_argument("--version", action="version", version=f"uas-planner {__version__}")
    commands = result.add_subparsers(dest="command", required=True)
    display = commands.add_parser(
        "study-osm-prepare", help="Explicitly verify/build a bounded regional OSM display cache"
    )
    display.add_argument("directory", type=Path)
    display.add_argument("--cache-root", type=Path)
    display.add_argument(
        "--refresh", action="store_true", help="Reverify sources and rebuild derived display data"
    )
    for name in ("ofm-fetch", "ofm-import", "ofm-inspect", "ofm-rebuild", "ofm-preview"):
        command = commands.add_parser(name, help="Independent OFM snapshot/display workflow")
        if name in ("ofm-fetch", "ofm-import"):
            command.add_argument("--cycle", required=True)
            command.add_argument("--region", type=Path)
        if name == "ofm-import":
            command.add_argument("--archive", type=Path, required=True)
            command.add_argument("--publication", type=Path, required=True)
        if name not in ("ofm-fetch", "ofm-import"):
            command.add_argument("directory", type=Path)
        if name != "ofm-inspect":
            command.add_argument("--output", type=Path, required=True)
    exposure = commands.add_parser(
        "study-pedestrian-prepare",
        help="Replay historical undirected pedestrian preparation from saved sources",
    )
    demand = commands.add_parser(
        "study-pedestrian-demand", help="Prepare and save only the pedestrian demand stage"
    )
    for preparation in (exposure, demand):
        preparation.add_argument("directory", type=Path)
        preparation.add_argument("--boundaries", type=Path, required=True)
        preparation.add_argument("--boundary-release", required=True)
        preparation.add_argument(
            "--walking-demand-factor",
            type=float,
            default=1.0,
            help="Multiply baseline daily walking trips by a positive factor (default: %(default)s)",
        )
    exposure.add_argument("--mid-workbook", type=Path, required=True)
    exposure.add_argument(
        "--legacy-walking-network",
        action="store_true",
        required=True,
        help="Explicitly select historical undirected walking-network replay",
    )
    rate_source = demand.add_mutually_exclusive_group()
    rate_source.add_argument("--mid-workbook", type=Path, help="SAE municipal workbook")
    rate_source.add_argument(
        "--walking-rates",
        type=Path,
        help="Direct walking rates CSV (default: bundled hannover-b2-walking-rates.csv)",
    )
    demand.add_argument("--model", default="H0", help="Demand model ID (default: %(default)s)")
    compare_h0 = commands.add_parser(
        "study-pedestrian-compare-h0", help="Check the H0 basis of two saved pedestrian results"
    )
    for side in ("left", "right"):
        compare_h0.add_argument(side, type=Path, help="D, E or historical D.3 bundle")
        compare_h0.add_argument(
            f"--{side}-assignment", type=Path, help="Recorded D bundle for an E input"
        )
    assignment = commands.add_parser(
        "study-pedestrian-assign",
        help="Replay historical undirected assignment from a saved H bundle",
    )
    assignment.add_argument("directory", type=Path)
    assignment.add_argument("--demand-bundle", type=Path, required=True)
    assignment.add_argument(
        "--legacy-walking-network",
        action="store_true",
        required=True,
        help="Explicitly select historical undirected walking-network replay",
    )
    assignment.add_argument(
        "--model", default="D0", help="Destination model ID (default: %(default)s)"
    )
    candidates = commands.add_parser(
        "study-pedestrian-candidates", help="Generate spatial A1 candidates from a saved H bundle"
    )
    candidates.add_argument("directory", type=Path)
    candidates.add_argument("--demand-bundle", type=Path, required=True)
    walking = candidates.add_mutually_exclusive_group(required=True)
    walking.add_argument("--walking-network", type=Path, help="Verified WP1 source-ID graph")
    walking.add_argument(
        "--legacy-walking-network",
        action="store_true",
        help="Replay historical coordinate-based A1",
    )
    candidates.add_argument("--strategy", choices=STRATEGIES, default="knn")
    candidates.add_argument("--walk-limit-m", type=float, default=WALK_LIMIT_M)
    candidates.add_argument(
        "--seed", type=int, default=DEFAULT_SEED, help="Stratified sampling seed"
    )
    candidates.add_argument("--output-root", type=Path)
    weighting = commands.add_parser(
        "study-pedestrian-weight", help="Apply destination weights to a spatial A1 bundle"
    )
    weighting.add_argument("--a1-bundle", type=Path, required=True)
    weighting.add_argument("--output-root", type=Path)
    weighting.add_argument("--attractiveness-bundle", type=Path)
    decay = weighting.add_mutually_exclusive_group()
    decay.add_argument(
        "--model",
        choices=("D0", "M4", "legacy"),
        default="M4",
        help="Bundled destination model (default: %(default)s)",
    )
    decay.add_argument("--decay-config", type=Path, help="Read a distance decay JSON file")
    weighting.add_argument(
        "--decay-offset-unit", choices=("m", "km"), help="Unit of d0 for shifted inverse power"
    )
    rescore = commands.add_parser(
        "study-pedestrian-rescore-a1", help="Embed full destination scores into a spatial A1 copy"
    )
    rescore.add_argument("--a1-bundle", type=Path, required=True)
    rescore.add_argument("--attractiveness-bundle", type=Path, required=True)
    rescore.add_argument("--output-root", type=Path)
    attractiveness = commands.add_parser(
        "study-pedestrian-attractiveness",
        help="Score destinations of the fixed historical undirected A1",
    )
    attractiveness.add_argument("--a1-bundle", type=Path, required=True)
    attractiveness.add_argument("--study", type=Path, required=True)
    attractiveness.add_argument("--tag-mapping", type=Path, required=True)
    attractiveness.add_argument("--rates", type=Path, required=True)
    attractiveness.add_argument(
        "--full-rate-table", type=Path, help="Enable full-destination scenario scoring"
    )
    attractiveness.add_argument("--output-root", type=Path, required=True)
    attractiveness.add_argument(
        "--attractiveness", choices=("legacy", "facility-based"), default="legacy"
    )
    for preparation in (exposure, assignment, candidates):
        preparation.add_argument(
            "--max-destinations",
            type=int,
            default=DESTINATION_LIMIT,
            help="Maximum destinations per origin (default: %(default)s)",
        )
    exposure.add_argument(
        "--artifacts-only", action="store_true", help="Publish the A1 bundle only"
    )
    estimate = commands.add_parser(
        "study-pedestrian-exposure", help="Estimate exposure from a saved D bundle"
    )
    estimate.add_argument("--assignment-bundle", type=Path, required=True)
    estimate.add_argument("--model", default="E0", help="Exposure model ID (default: %(default)s)")
    estimate.add_argument(
        "--profile-package",
        type=Path,
        help="Directory of a schema-v1 temporal profile package (required for E1 and E2)",
    )
    arrival = commands.add_parser(
        "study-pedestrian-arrival-aware", help="Find Pareto routes on a saved flight graph"
    )
    arrival.add_argument("--flight-graph", type=Path, required=True)
    arrival.add_argument("--exposure-bundle", type=Path, required=True)
    arrival.add_argument("--departure", required=True, help="ISO timestamp with UTC offset")
    arrival.add_argument("--speed-m-s", required=True)
    arrival.add_argument("--distance-budget-m", required=True)
    arrival.add_argument("--label-limit", type=int)
    arrival.add_argument("--mode", choices=("prospective", "legacy"), default="prospective")
    arrival.add_argument(
        "--mission-expectations", type=Path, help="Trusted prospective mission JSON"
    )
    arrival.add_argument(
        "--acceptance-sha256", help="Independently retained acceptance receipt digest"
    )
    arrival.add_argument("--duration-limit-s")
    arrival.add_argument("--method", choices=("monotone", "reference"), default="monotone")
    route_score = commands.add_parser(
        "study-pedestrian-score-route", help="Score an existing flight under both exposure policies"
    )
    route_score.add_argument("--exposure-bundle", type=Path, required=True)
    route_score.add_argument(
        "--route", type=Path, required=True, help="O route.json or a GeoJSON line"
    )
    route_score.add_argument("--departure", required=True, help="ISO timestamp with UTC offset")
    route_score.add_argument("--speed-m-s", type=float, required=True)
    route_score.add_argument("--output-root", type=Path, help="Publish the score with provenance")
    optimization = commands.add_parser(
        "study-pedestrian-optimize", help="Plan a flight using a selected E bundle"
    )
    optimization.add_argument("directory", type=Path)
    optimization.add_argument("--exposure-bundle", type=Path, required=True)
    optimization.add_argument("--scenario", type=Path, required=True)
    optimization.add_argument("--terrain", type=Path)
    optimization.add_argument("--start-id", required=True)
    optimization.add_argument("--end-id", required=True)
    optimization.add_argument("--start-coordinate", type=float, nargs=2, metavar=("LON", "LAT"))
    optimization.add_argument("--end-coordinate", type=float, nargs=2, metavar=("LON", "LAT"))
    optimization.add_argument(
        "--approach", default="O0", help="Optimization approach ID (default: %(default)s)"
    )
    optimization.add_argument(
        "--solver", default="astar", choices=("astar", "dijkstra", "abitstar")
    )
    optimization.add_argument(
        "--planning-mode", default="research", choices=("strict", "conservative", "research")
    )
    optimization.add_argument(
        "--duration-mode", default="automatic", choices=("explicit", "automatic")
    )
    optimization.add_argument("--distance-weight", type=float)
    optimization.add_argument("--exposure-weight", type=float)
    optimization.add_argument("--cell-m", type=float)
    optimization.add_argument("--time-budget-s", type=float)
    optimization.add_argument("--corridor-margin-m", type=float)
    optimization.add_argument("--random-seed", type=int, help="Fixed ABIT* seed")
    regional_route = commands.add_parser(
        "study-route", help="Plan a weighted regional route offline"
    )
    regional_route.add_argument("directory", type=Path)
    regional_route.add_argument("--scenario", type=Path, required=True)
    regional_route.add_argument("--terrain", type=Path)
    regional_route.add_argument("--start-id", required=True)
    regional_route.add_argument("--end-id", required=True)
    regional_route.add_argument("--cell-m", type=float, default=250)
    regional_route.add_argument(
        "--algorithm", choices=("astar", "dijkstra", "abitstar"), default="astar"
    )
    regional_route.add_argument(
        "--objective", choices=("risk", "distance", "pedestrian_exposure"), default="risk"
    )
    regional_route.add_argument(
        "--planning-mode", choices=("strict", "conservative", "research"), default="research"
    )
    regional_route.add_argument("--background-cost", type=float, default=0)
    regional_route.add_argument(
        "--risk-weight",
        type=float,
        default=0.9,
        help="Deprecated for regional risk; fixed fusion weights are used.",
    )
    regional_route.add_argument(
        "--distance-weight",
        type=float,
        default=0.1,
        help="Distance weight for pedestrian exposure routing (default: 0.1).",
    )
    regional_route.add_argument(
        "--exposure-weight",
        type=float,
        default=0.9,
        help="Exposure weight for pedestrian exposure routing (default: 0.9).",
    )
    regional_route.add_argument("--include-population", action="store_true")
    regional_route.add_argument("--population-weight", type=float, default=1.0)
    regional_route.add_argument("--time-budget-s", type=float, default=3)
    regional_route.add_argument("--random-seed", type=int, help="Fixed ABIT* seed")
    regional_route.add_argument("--output", type=Path)
    restriction_fetch = commands.add_parser(
        "restrictions-fetch", help="Preserve official temporary restrictions and notice receipts"
    )
    restriction_fetch.add_argument("--bounds", type=float, nargs=4, required=True)
    restriction_fetch.add_argument("--output", type=Path, required=True)
    restriction_fetch.add_argument("--notice-url", action="append", default=[])
    terrain = commands.add_parser("terrain-fetch", help="Acquire bounded native DGM1 tiles")
    terrain.add_argument(
        "--bounds", type=float, nargs=4, required=True, metavar=("WEST", "SOUTH", "EAST", "NORTH")
    )
    terrain.add_argument("--output", type=Path, required=True)
    terrain.add_argument("--resume", action="store_true")
    terrain.add_argument("--workers", type=int, default=1, choices=(1, 2, 3))
    prepare = commands.add_parser(
        "study-prepare", help="Prepare fixed-altitude regional constraints offline"
    )
    prepare.add_argument("directory", type=Path)
    prepare.add_argument("--scenario", type=Path, required=True)
    prepare.add_argument("--terrain", type=Path)
    prepare.add_argument("--output", type=Path, required=True)
    check = commands.add_parser(
        "study-check", help="Check a regional point, complete motion or endpoint connector offline"
    )
    check.add_argument("directory", type=Path)
    check.add_argument("--scenario", type=Path, required=True)
    check.add_argument("--terrain", type=Path)
    check.add_argument(
        "--query", type=Path, required=True, help="WGS84 GeoJSON Point or LineString geometry"
    )
    check.add_argument("--mode", choices=("strict", "conservative", "research"), default="strict")
    check.add_argument("--output", type=Path)
    population = commands.add_parser(
        "study-population", help="Inspect native GHSL region or corridor offline"
    )
    population.add_argument("directory", type=Path)
    population.add_argument(
        "--query", type=Path, help="GeoJSON geometry in WGS84; omit for the study region"
    )
    population.add_argument("--corridor-m", type=float, default=0)
    population.add_argument("--cells", action="store_true")
    population.add_argument("--output", type=Path)
    population.add_argument("--svg", type=Path, help="Standalone native population crop preview")
    study = commands.add_parser("study-fetch", help="Acquire a complete regional source snapshot")
    study.add_argument("--config", type=Path, required=True)
    study.add_argument("--output", type=Path, required=True)
    study.add_argument("--resume", action="store_true")
    study.add_argument("--cache", type=Path, default=Path(".cache/source-downloads"))
    study_inspect = commands.add_parser("study-inspect", help="Verify regional sources offline")
    study_inspect.add_argument("directory", type=Path)
    rebuild = commands.add_parser("study-rebuild", help="Rebuild regional derivatives offline")
    rebuild.add_argument("directory", type=Path)
    rebuild.add_argument("--output", type=Path, required=True)
    configure = commands.add_parser("study-configure", help="Regenerate a region from its sites")
    configure.add_argument("--config", type=Path, required=True)
    configure.add_argument("--margin-m", type=float, required=True)
    configure.add_argument("--output", type=Path, required=True)
    fetch = commands.add_parser("fetch", help="Acquire, save, and verify a new dataset")
    for name in ("west", "south", "east", "north"):
        fetch.add_argument(f"--{name}", type=float, required=True)
    fetch.add_argument("--output", type=Path, required=True, help="New dataset directory")
    fetch.add_argument("--cache", type=Path, default=Path(".cache/osmnx"))
    inspect = commands.add_parser(
        "inspect", help="Reload and verify a local dataset without network"
    )
    inspect.add_argument("directory", type=Path)
    sample = commands.add_parser("sample", help="Create a synthetic offline demonstration dataset")
    sample.add_argument("--output", type=Path, required=True, help="New dataset directory")
    experiment = commands.add_parser(
        "experiment-fetch", help="Acquire a new bounded external-layer experiment"
    )
    experiment.add_argument(
        "--resume",
        action="store_true",
        help="Explicitly continue a verified incomplete acquisition",
    )
    experiment.add_argument("--config", type=Path, required=True)
    experiment.add_argument("--output", type=Path, required=True)
    external = commands.add_parser("experiment-inspect", help="Verify external payloads offline")
    external.add_argument("directory", type=Path)
    external.add_argument("--longitude", type=float)
    external.add_argument("--latitude", type=float)
    attach = commands.add_parser(
        "experiment-add-osm", help="Copy a verified matching OSM snapshot into an experiment"
    )
    attach.add_argument("directory", type=Path)
    attach.add_argument("--dataset", type=Path, required=True)
    demo = commands.add_parser(
        "route-demo", help="Create an explicitly synthetic offline routing experiment"
    )
    demo.add_argument("--output", type=Path, required=True)
    demo.add_argument("--low-risk", action="store_true", help="Synthetic building-risk detour")
    route = commands.add_parser("experiment-route", help="Plan a route from verified offline data")
    route.add_argument("directory", type=Path)
    route.add_argument("--cell-m", type=float, default=50)
    route.add_argument("--start", nargs=2, type=float, metavar=("LON", "LAT"))
    route.add_argument("--end", nargs=2, type=float, metavar=("LON", "LAT"))
    route.add_argument("--algorithm", choices=("astar", "dijkstra", "abitstar"), default="astar")
    route.add_argument("--planning-mode", choices=("strict", "research"), default="strict")
    route.add_argument("--objective", choices=("distance", "risk"), default="distance")
    route.add_argument("--risk-weight", type=float, default=0.9)
    route.add_argument("--distance-weight", type=float, default=0.1)
    route.add_argument("--background-cost", type=float)
    route.add_argument("--safety-distance-m", type=float, default=0)
    route.add_argument("--time-budget-s", type=float, default=3)
    route.add_argument("--random-seed", type=int, help="Fixed ABIT* seed")
    compare = commands.add_parser(
        "route-compare", help="Offline comparison with independent cost checks"
    )
    compare.add_argument("directory", type=Path)
    compare.add_argument("--start", nargs=2, type=float, metavar=("LON", "LAT"))
    compare.add_argument("--end", nargs=2, type=float, metavar=("LON", "LAT"))
    compare.add_argument("--planning-mode", choices=("strict", "research"), default="strict")
    compare.add_argument("--cell-m", type=float, default=25)
    compare.add_argument("--risk-weight", type=float, default=0.9)
    compare.add_argument("--distance-weight", type=float, default=0.1)
    compare.add_argument("--background-cost", type=float)
    compare.add_argument("--safety-distance-m", type=float, default=0)
    compare.add_argument("--time-budget-s", type=float, default=3)
    compare.add_argument("--repetitions", type=int, default=3)
    compare.add_argument("--output", type=Path, help="New comparison JSON; never overwrite")
    route.add_argument("--output", type=Path, help="New route GeoJSON file; never overwrite")
    logbook = commands.add_parser("logbook-export", help="Export a saved experiment batch")
    logbook.add_argument("--experiment-id", required=True)
    logbook.add_argument("--output", type=Path, required=True, help="Directory for CSV and GeoJSON")
    verify = commands.add_parser(
        "artifact-provenance-verify", help="Verify a bundle or delivery ZIP"
    )
    verify.add_argument("artifact", type=Path)
    verify.add_argument("--receipt", type=Path)
    pack = commands.add_parser(
        "artifact-provenance-pack", help="Package a bundle and write a delivery receipt"
    )
    pack.add_argument("directory", type=Path)
    pack.add_argument("output", type=Path)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command in {"artifact-provenance-verify", "artifact-provenance-pack"}:
            from uas_planner.storage.provenance import pack_artifact, verify_artifact

            result = (
                verify_artifact(args.artifact, receipt=args.receipt)
                if args.command == "artifact-provenance-verify"
                else pack_artifact(args.directory, args.output)
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "logbook-export":
            print(
                json.dumps(export_batch(RouteLogbook(), args.experiment_id, args.output), indent=2)
            )
            return 0
        if args.command == "study-osm-prepare":
            from uas_planner.core.osm_display import DisplayStore

            store = DisplayStore(
                args.cache_root or args.directory.resolve().parent / ".osm-display"
            )
            result = store.prepare(
                args.directory,
                refresh=args.refresh,
                progress=lambda state: print(json.dumps(state), file=sys.stderr),
            )
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "study-pedestrian-demand":
            from uas_planner.acquisition.pedestrian_demand import prepare_demand
            from uas_planner.core.pedestrian_demand import ScaledDemand

            result = prepare_demand(
                args.directory,
                args.mid_workbook,
                args.boundaries,
                boundary_release=args.boundary_release,
                model=args.model,
                demand_adjustment=ScaledDemand(args.walking_demand_factor),
                walking_rates=args.walking_rates,
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-compare-h0":
            from uas_planner.acquisition.pedestrian_h0_comparison import compare_h0

            result = compare_h0(
                args.left,
                args.right,
                left_assignment=args.left_assignment,
                right_assignment=args.right_assignment,
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0 if result["status"] == "common_h0" else 1
        if args.command == "study-pedestrian-assign":
            from uas_planner.acquisition.pedestrian_assignment import prepare_assignment

            result = prepare_assignment(
                args.directory,
                args.demand_bundle,
                legacy_walking_network=args.legacy_walking_network,
                model=args.model,
                max_destinations=args.max_destinations,
                progress=lambda message: print(message, file=sys.stderr, flush=True),
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-candidates":
            from uas_planner.acquisition.pedestrian_candidate_paths import prepare_candidates

            result = prepare_candidates(
                args.directory,
                args.demand_bundle,
                walking_network=args.walking_network,
                legacy_walking_network=args.legacy_walking_network,
                strategy=args.strategy,
                max_destinations=args.max_destinations,
                walk_limit_m=args.walk_limit_m,
                seed=args.seed,
                output_root=args.output_root,
                progress=lambda message: print(message, file=sys.stderr, flush=True),
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-attractiveness":
            from uas_planner.acquisition.pedestrian_attractiveness import prepare_attractiveness

            result = prepare_attractiveness(
                args.a1_bundle,
                args.study,
                args.tag_mapping,
                args.rates,
                args.output_root,
                mode=args.attractiveness,
                full_rate_table=args.full_rate_table,
            )
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "study-pedestrian-rescore-a1":
            from uas_planner.acquisition.pedestrian_candidate_paths import rescore_candidates

            result = rescore_candidates(
                args.a1_bundle, args.attractiveness_bundle, output_root=args.output_root
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-weight":
            from uas_planner.acquisition.pedestrian_candidate_paths import weight_candidates

            result = weight_candidates(
                args.a1_bundle,
                output_root=args.output_root,
                attractiveness_bundle=args.attractiveness_bundle,
                model=args.model,
                decay_config=args.decay_config,
                decay_offset_unit=args.decay_offset_unit,
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-exposure":
            from uas_planner.acquisition.pedestrian_exposure import prepare_exposure

            result = prepare_exposure(
                args.assignment_bundle, model=args.model, profile_package=args.profile_package
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-arrival-aware":
            from uas_planner.acquisition.arrival_aware_replay import solve_saved_graph
            from uas_planner.core.geodata import read_json

            result = solve_saved_graph(
                args.flight_graph,
                args.exposure_bundle,
                args.departure,
                args.speed_m_s,
                args.distance_budget_m,
                label_limit=args.label_limit,
                method=args.method,
                mode=args.mode,
                duration_limit_s=args.duration_limit_s,
                acceptance_sha256=args.acceptance_sha256,
                expected_mission=read_json(args.mission_expectations)
                if args.mission_expectations
                else None,
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-score-route":
            from uas_planner.acquisition.route_exposure_replay import (
                publish_route_score,
                score_saved_route,
            )
            from uas_planner.core.geodata import read_json

            result = (
                score_saved_route(
                    args.exposure_bundle, read_json(args.route), args.departure, args.speed_m_s
                )
                if args.output_root is None
                else publish_route_score(
                    args.exposure_bundle,
                    args.route,
                    args.departure,
                    args.speed_m_s,
                    args.output_root,
                )
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-optimize":
            from uas_planner.acquisition.pedestrian_optimization import (
                FlightDomain,
                prepare_optimization,
            )
            from uas_planner.core.geodata import read_json

            request = {
                name: value
                for name in (
                    "start_id",
                    "end_id",
                    "start_coordinate",
                    "end_coordinate",
                    "planning_mode",
                    "duration_mode",
                    "distance_weight",
                    "exposure_weight",
                    "cell_m",
                    "time_budget_s",
                    "corridor_margin_m",
                    "random_seed",
                )
                if (value := getattr(args, name)) is not None
            }
            request["scenario"] = read_json(args.scenario)
            result = prepare_optimization(
                args.exposure_bundle,
                FlightDomain(args.directory, args.terrain),
                request,
                approach=args.approach,
                solver=args.solver,
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-pedestrian-prepare":
            from uas_planner.acquisition.pedestrian import prepare_product
            from uas_planner.core.pedestrian_demand import ScaledDemand

            result = prepare_product(
                args.directory,
                args.mid_workbook,
                args.boundaries,
                boundary_release=args.boundary_release,
                legacy_walking_network=args.legacy_walking_network,
                max_destinations=args.max_destinations,
                artifacts_only=args.artifacts_only,
                progress=lambda message: print(message, file=sys.stderr, flush=True),
                demand_adjustment=ScaledDemand(args.walking_demand_factor),
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command.startswith("ofm-"):
            from uas_planner.acquisition.ofm import acquire_ofm, rebuild_ofm
            from uas_planner.ofm.preview import export_preview
            from uas_planner.ofm.snapshot import import_snapshot, load_snapshot, read

            if args.command == "ofm-fetch":
                result = acquire_ofm(
                    args.cycle, args.output, region=read(args.region) if args.region else None
                )
            elif args.command == "ofm-import":
                result = import_snapshot(
                    args.archive,
                    args.publication,
                    args.output,
                    cycle=args.cycle,
                    region=read(args.region) if args.region else None,
                )
            elif args.command == "ofm-rebuild":
                result = rebuild_ofm(args.directory, args.output)
            elif args.command == "ofm-preview":
                export_preview(args.directory, args.output)
                result = {"preview": str(args.output), "offline": True}
            else:
                result = load_snapshot(args.directory)
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "study-route":
            from uas_planner.core.geodata import read_json
            from uas_planner.core.regional_routing import plan_regional_route
            from uas_planner.core.routing import route_geojson

            controls = {
                name: getattr(args, name)
                for name in (
                    "cell_m",
                    "algorithm",
                    "objective",
                    "planning_mode",
                    "background_cost",
                    "risk_weight",
                    "distance_weight",
                    "exposure_weight",
                    "include_population",
                    "population_weight",
                    "time_budget_s",
                    "random_seed",
                )
            }
            recorded_request = {
                **controls,
                "dataset_id": args.directory.name,
                "terrain_id": args.terrain.name if args.terrain else None,
                "start_id": args.start_id,
                "end_id": args.end_id,
                "scenario_file": str(args.scenario),
            }
            with RouteLogbook().record("regional_cli", recorded_request) as finish:
                scenario = read_json(args.scenario)
                recorded_request["scenario"] = scenario
                result = plan_regional_route(
                    args.directory,
                    scenario,
                    args.start_id,
                    args.end_id,
                    terrain_directory=args.terrain,
                    **controls,
                )
                finish(result)
            if args.output:
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(route_geojson(result), stream, indent=2, allow_nan=False)
                    stream.write("\n")
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "restrictions-fetch":
            from uas_planner.acquisition.restrictions import acquire_restrictions

            result = acquire_restrictions(args.bounds, args.output, args.notice_url)
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "terrain-fetch":
            from uas_planner.acquisition.terrain import acquire_terrain

            result = acquire_terrain(
                args.bounds, args.output, resume=args.resume, workers=args.workers
            )
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command in ("study-prepare", "study-population", "study-check"):
            from shapely.geometry import box, shape

            from uas_planner.acquisition.study import finite_number, inspect_study
            from uas_planner.core.geodata import read_json
            from uas_planner.core.regional import (
                PopulationInspector,
                RegionalConstraints,
                metric_geometry,
                prepare_regional,
            )

            if args.command == "study-prepare":
                result = prepare_regional(
                    args.directory,
                    read_json(args.scenario),
                    args.output,
                    terrain_directory=args.terrain,
                )
            elif args.command == "study-check":
                geometry = shape(read_json(args.query))
                if geometry.geom_type not in ("Point", "LineString") or geometry.is_empty:
                    raise ValueError("Constraint query must be a nonempty Point or LineString.")
                coordinates = list(geometry.coords)
                model = RegionalConstraints(
                    args.directory, read_json(args.scenario), terrain_directory=args.terrain
                )
                result = model.check(coordinates, mode=args.mode)
                if args.output:
                    with args.output.open("x", encoding="utf-8") as stream:
                        json.dump(result, stream, indent=2, allow_nan=False)
                        stream.write("\n")
            else:
                manifest = inspect_study(args.directory)
                geometry = (
                    shape(read_json(args.query))
                    if args.query
                    else box(
                        *[
                            manifest["config"]["bounds"][k]
                            for k in ("west", "south", "east", "north")
                        ]
                    )
                )
                geometry = metric_geometry(geometry)
                finite_number(args.corridor_m, 0, 1000, "Corridor width")
                if args.corridor_m:
                    geometry = geometry.buffer(args.corridor_m / 2)
                inspector = PopulationInspector(args.directory, manifest)
                result = inspector.query(geometry, include_cells=args.cells)
                if args.svg:
                    inspector.svg(args.svg)
                if args.output:
                    with args.output.open("x", encoding="utf-8") as stream:
                        json.dump(result, stream, indent=2, allow_nan=False)
                        stream.write("\n")
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command.startswith("study-"):
            from dataclasses import asdict

            from uas_planner.acquisition.study import (
                acquire_study,
                inspect_study,
                rebuild_study,
                region_for_locations,
                validate_study,
            )
            from uas_planner.core.geodata import read_json

            if args.command == "study-fetch":
                result = acquire_study(
                    read_json(args.config),
                    args.output,
                    resume=args.resume,
                    download_cache=args.cache,
                )
            elif args.command == "study-rebuild":
                result = rebuild_study(args.directory, args.output)
            elif args.command == "study-configure":
                result = read_json(args.config)
                result["bounds"] = asdict(region_for_locations(result["locations"], args.margin_m))
                result["detour_margin_m"] = args.margin_m
                validate_study(result)
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(result, stream, indent=2, allow_nan=False)
                    stream.write("\n")
            else:
                result = inspect_study(args.directory)
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0
        if args.command == "route-demo":
            from uas_planner.route_demo import create_route_demo

            print(
                json.dumps(
                    create_route_demo(args.output, low_risk=args.low_risk),
                    indent=2,
                    allow_nan=False,
                )
            )
            return 0
        if args.command == "route-compare":
            from uas_planner.legacy.comparison import compare_routes
            from uas_planner.legacy.experiment import load_experiment

            manifest = load_experiment(args.directory)
            result = compare_routes(
                args.directory,
                manifest,
                cell_m=args.cell_m,
                risk_weight=args.risk_weight,
                distance_weight=args.distance_weight,
                background_cost=args.background_cost,
                safety_distance_m=args.safety_distance_m,
                time_budget_s=args.time_budget_s,
                planning_mode=args.planning_mode,
                repetitions=args.repetitions,
                endpoints={
                    name: getattr(args, name) or manifest["config"][name]
                    for name in ("start", "end")
                },
                record_run=partial(RouteLogbook().record, "comparison_cli"),
            )
            if args.output:
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(result, stream, indent=2, allow_nan=False)
                    stream.write("\n")
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0 if result["status"] == "complete" else 2
        if args.command == "experiment-route":
            from uas_planner.core.routing import route_geojson
            from uas_planner.legacy.experiment import load_experiment
            from uas_planner.legacy.planning import plan_saved_route

            controls = {
                name: getattr(args, name)
                for name in (
                    "cell_m",
                    "planning_mode",
                    "algorithm",
                    "objective",
                    "risk_weight",
                    "distance_weight",
                    "background_cost",
                    "safety_distance_m",
                    "time_budget_s",
                    "random_seed",
                )
            }
            recorded_request = {
                **controls,
                "dataset_id": args.directory.name,
                "start_coordinate": args.start,
                "end_coordinate": args.end,
            }
            with RouteLogbook().record("experiment_cli", recorded_request) as finish:
                manifest = load_experiment(args.directory)
                endpoints = {
                    name: getattr(args, name) or manifest["config"][name]
                    for name in ("start", "end")
                }
                result = plan_saved_route(args.directory, manifest, endpoints=endpoints, **controls)
                finish(result)
            if args.output:
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(route_geojson(result), stream, indent=2, allow_nan=False)
                    stream.write("\n")
            print(json.dumps(result, indent=2, allow_nan=False))
            return 0 if result["status"] == "success" else 2
        if args.command.startswith("experiment-"):
            from uas_planner.core.geodata import read_json
            from uas_planner.legacy.experiment import inspect_location, load_experiment

            if args.command == "experiment-add-osm":
                import shutil

                manifest = load_experiment(args.directory)
                _, osm_metadata = load_dataset(args.dataset)
                if osm_metadata["query_bounds"] != manifest["config"]["bounds"]:
                    raise ValueError("OSM and experiment bounds must match exactly.")
                target = args.directory / "osm"
                target.mkdir(exist_ok=False)
                for name in ("features.gpkg", "metadata.json"):
                    shutil.copy2(args.dataset / name, target / name)
                load_dataset(target)
            elif args.command == "experiment-fetch":
                from uas_planner.acquisition.external import acquire_experiment

                manifest = acquire_experiment(
                    read_json(args.config), args.output, resume=args.resume
                )
            else:
                manifest = load_experiment(args.directory)
                if (args.longitude is None) != (args.latitude is None):
                    raise ValueError("Supply both longitude and latitude.")
                if args.longitude is not None:
                    manifest = inspect_location(
                        args.directory, manifest, args.longitude, args.latitude
                    )
            print(json.dumps(manifest, indent=2, allow_nan=False))
            return 0
        if args.command == "fetch":
            # Import the network adapter only for acquisition, never for inspect.
            from uas_planner.acquisition.osm import TAGS, acquire

            area = BoundingBox(args.west, args.south, args.east, args.north)
            if args.output.exists():
                raise FileExistsError(f"Output already exists: {args.output}")
            started = datetime.now(timezone.utc).isoformat()
            frame = acquire(area, args.cache)
            frame.attrs["acquisition_started_at_utc"] = started
            frame.attrs["acquisition_finished_at_utc"] = datetime.now(timezone.utc).isoformat()
            save_dataset(frame, args.output, area, TAGS)
            directory = args.output
        elif args.command == "sample":
            from uas_planner.sample import create_sample

            create_sample(args.output)
            directory = args.output
        else:
            directory = args.directory
        frame, metadata = load_dataset(directory)
        summary = {
            "dataset": str(directory.resolve()),
            "feature_count": len(frame),
            "crs": frame.crs.to_string(),
            "feature_bounds": frame.total_bounds.tolist() if not frame.empty else None,
            "geometry_counts": frame.geom_type.value_counts().to_dict(),
            "query_bounds": metadata["query_bounds"],
            "sha256": metadata["sha256"],
            "verified": True,
            "synthetic": metadata.get("synthetic", False),
        }
        print(json.dumps(summary, indent=2, allow_nan=False))
        return 0
    except KeyboardInterrupt:
        print(
            "Cancelled. No completed dataset is guaranteed; check the output directory.",
            file=sys.stderr,
        )
        return 130
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
