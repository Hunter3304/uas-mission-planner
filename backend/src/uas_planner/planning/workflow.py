"""Prepare or reuse planning artifacts, then execute the chosen flight optimization."""

import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from shutil import rmtree
from zipfile import BadZipFile

from uas_planner.core.geodata import checksum, read_json, signature
from uas_planner.flight.arrival_aware_replay import solve_generated_graph, solve_saved_graph
from uas_planner.flight.flight_graph_compatibility import verify_graph_mission
from uas_planner.flight.flight_interval import stored_rational, utc_instant
from uas_planner.flight.optimization import FlightDomain, optimize_routes, save_optimization
from uas_planner.flight.pedestrian_routing import REFERENCE_DENSITY
from uas_planner.flight.routing import route_geojson
from uas_planner.pedestrian.artifacts.assignment import COLLECTION as ASSIGNMENTS
from uas_planner.pedestrian.artifacts.candidates import COLLECTION as CANDIDATES
from uas_planner.pedestrian.artifacts.candidates import load_candidates
from uas_planner.pedestrian.artifacts.demand import COLLECTION as DEMAND
from uas_planner.pedestrian.artifacts.exposure import COLLECTION as EXPOSURES
from uas_planner.pedestrian.artifacts.exposure import load_exposure
from uas_planner.pedestrian.demand.estimation import prepare_demand
from uas_planner.pedestrian.destinations.attractiveness import COLLECTION as SCORES
from uas_planner.pedestrian.destinations.attractiveness import prepare_attractiveness
from uas_planner.pedestrian.destinations.candidates import prepare_candidates
from uas_planner.pedestrian.destinations.weighting import weight_candidates
from uas_planner.pedestrian.exposure.estimation import prepare_exposure
from uas_planner.planning.inputs import E_MODELS, PROJECT, REFERENCE_A1, VERSION, rate_tables
from uas_planner.planning.mission_graph import (
    assessment_horizon,
    graph_preparation_action,
    prepare_mission_graph,
)
from uas_planner.storage.artifacts import PublicationBlocked, publish_staged_directory
from uas_planner.storage.flight_graph_bundle import load_flight_artifact
from uas_planner.storage.provenance import read_manifest, verify_artifact
from uas_planner.storage.walking_lineage import NETWORK_TYPE

COLLECTIONS = {
    "H": DEMAND,
    "network": NETWORK_TYPE,
    "A1": CANDIDATES,
    "attractiveness": SCORES,
    "D": ASSIGNMENTS,
    "E": EXPOSURES,
}
B2_RATES = "c7c3353dae5d0d24662791b9e000683dc66075d3e3bbfc1504c0ed622b896deb"
SCENARIO_DEFAULTS = {
    "timezone": "Europe/Berlin",
    "clearance_m": 0,
    "vertical_clearance_m": 0,
    "vertical_reference_policy": "source",
    "nhn_msl_offset_m": 0,
    "nhn_msl_uncertainty_m": 0,
    "building_unknown_height": "unresolved",
    "research_geometry": "original",
    "research_geometry_buffer_m": 20,
    "zone_assessments": {},
    "restriction_notices": [],
    "max_source_age_days": 7,
}


def assessment_assumptions(scenario):
    return {
        **SCENARIO_DEFAULTS,
        **{
            key: value
            for key, value in scenario.items()
            if key not in {"mission_start", "mission_end"}
        },
    }


class PlanningWorkflow:
    def __init__(self, inputs, dataset_path, restriction_scenario):
        self.inputs = inputs
        self.dataset_path = dataset_path
        self.restriction_scenario = restriction_scenario
        self.dataset_id = inputs.study.name

    def _source_problems(self):
        problems = []
        boundary = self.inputs.configured("boundaries")
        if (
            boundary is None
            or not boundary.is_file()
            or not self.inputs.config.get("boundary_release")
        ):
            problems.append("Register municipal boundaries and their release.")
        study = read_json(self.inputs.study / "study.json")
        pbfs = [p for p in study.get("osm_raw_paths", ()) if p.endswith(".pbf")]
        for name in ("population.tif", "osm/features.gpkg", *pbfs):
            if not (self.inputs.study / name).is_file():
                problems.append(f"Missing study input: {name}.")
        if not pbfs:
            problems.append("The study has no registered raw OSM PBF.")
        rates = self.inputs.configured("walking_rates")
        if rates is not None and (not rates.is_file() or checksum(rates) != B2_RATES):
            problems.append("The registered rate CSV must match the archived H0–B2 rates.")
        return problems

    def _flight_inputs(self, request):
        options = dict(request["mission"])
        terrain_id = options.pop("terrain_id", None)
        domain = FlightDomain(
            self.inputs.study, self.dataset_path(terrain_id) if terrain_id else None
        )
        options["scenario"] = self.restriction_scenario(self.dataset_id, options)
        options.pop("profile_id", None)
        solver = options.pop("algorithm", "astar")
        return domain, options, solver

    def _accepted_graph(self, mission, domain, exposure_version=None, distance_budget=None):
        scenario = mission["scenario"]
        departure = utc_instant(scenario["mission_start"])
        for graph in self.inputs.config.get("flight_graphs", ()):
            path = self.inputs.local(graph["path"])
            acceptance = self.inputs.local(graph["acceptance"])
            if not path.is_dir() or not acceptance.is_file():
                continue
            expected = read_json(acceptance)
            if utc_instant(expected["approved_departure"]) != departure:
                continue
            manifest = read_json(path / "manifest.json")
            stored = manifest["mission"]
            if (
                manifest.get("schema_version") != 3
                or expected.get("graph_version") != manifest["version"]
                or expected.get("assessment_identity") != stored["assessment_identity"]
                or signature(expected) != graph["acceptance_sha256"]
            ):
                continue
            if stored["endpoint_ids"] != {"start": mission["start_id"], "end": mission["end_id"]}:
                continue
            if stored["endpoint_overrides"] != {
                name: mission[f"{name}_coordinate"]
                for name in ("start", "end")
                if mission.get(f"{name}_coordinate") is not None
            }:
                continue
            if stored["planning_mode"] != mission.get("planning_mode", "research"):
                continue
            if stored["speed_m_s"] != scenario["speed_m_s"]:
                continue
            sources = stored["source_identities"]
            if (
                sources.get("study_manifest_sha256") != self.inputs.study_hash
                or domain.terrain_directory is None
                or sources.get("terrain_signature")
                != signature(read_json(domain.terrain_directory / "terrain.json"))
            ):
                continue
            matching = [
                assessment["constraint_provenance"]["scenario"]
                for assessment in stored["assessments"]
                if utc_instant(assessment["required_interval"]["mission_start"]) == departure
            ]
            if not matching:
                continue
            if assessment_assumptions(matching[0]) != assessment_assumptions(scenario):
                continue
            if exposure_version or distance_budget is not None:
                artifact = load_flight_artifact(path)
                screened = artifact.receipt.get("exposure") or {}
                if exposure_version:
                    windows = {
                        item["window"]["id"]
                        for item in screened.get("scorer_provenance", {}).values()
                        if item["artifact_version"] == exposure_version
                    }
                    required = (
                        assessment_horizon(domain, mission, distance_budget)[1]
                        if distance_budget is not None
                        else ()
                    )
                    if not windows or not set(required) <= windows:
                        continue
                if distance_budget is None:
                    return path, expected, graph["acceptance_sha256"]
                try:
                    verify_graph_mission(
                        artifact,
                        scenario["mission_start"],
                        stored_rational(scenario["speed_m_s"]),
                        stored_rational(distance_budget),
                        duration_limit_s=None,
                        expected=expected,
                        acceptance_sha256=graph["acceptance_sha256"],
                    )
                except ValueError:
                    continue
            return path, expected, graph["acceptance_sha256"]
        suffix = " and exposure version." if exposure_version else "."
        raise ValueError(
            "No accepted flight graph matches this departure, endpoints and flight settings"
            + suffix
        )

    def preview(self, request):
        problems, artifacts = [], {}
        flight_graph = None
        build = request["preparation"] == "source"
        a1_version = self.inputs.a1_version if not build else None
        try:
            artifacts = self.inputs.resolve(
                request["exposure_model"], a1_version=a1_version, reuse=not build
            )
        except (ValueError, KeyError, OSError) as exc:
            problems.append(str(exc))
        if build:
            problems.extend(self._source_problems())
        else:
            archive = self.inputs.reference_archive() if a1_version == REFERENCE_A1 else None
            if "A1" not in artifacts and archive is None:
                problems.append(
                    f"A1 {a1_version} is unavailable. Register it or select Build from source."
                )
            if "attractiveness" not in artifacts and (archive or "A1" in artifacts):
                try:
                    version = artifacts.get("network") or self.inputs.reference_network_version(
                        archive
                    )
                    self._network_for_a1(version)
                except (ValueError, KeyError, OSError, BadZipFile) as exc:
                    problems.append(str(exc))
        try:
            domain, mission, _ = self._flight_inputs(request)
            if request["approach"] != "O0":
                budget = request["distance_budget_m"]
                horizon, windows = assessment_horizon(domain, mission, budget)
                try:
                    self._accepted_graph(mission, domain, artifacts.get("E"), budget)
                except (ValueError, KeyError, OSError):
                    action = graph_preparation_action(
                        self.inputs.logbook, domain, mission, budget, artifacts.get("E"), windows
                    )
                else:
                    action = "reuse"
                flight_graph = {"action": action, "interval": horizon, "windows": windows}
        except (ValueError, KeyError, OSError) as exc:
            problems.append(str(exc))
        return {
            "artifacts": artifacts,
            "problems": problems,
            "reference_a1": a1_version,
            "flight_graph": flight_graph,
        }

    def _network_for_a1(self, version):
        if version is not None:
            bundle = self.inputs.bundle(NETWORK_TYPE, version)
            if bundle is not None:
                return bundle[0]
        path = self.inputs.configured("walking_network")
        if path is not None and path.is_dir():
            manifest, _ = read_manifest(path)
            if manifest.get("type") == NETWORK_TYPE and manifest.get("version") == version:
                return path
        raise ValueError(
            "Facility scoring requires the archived A1's exact directed walking network."
        )

    def _build_network(self):
        builder = PROJECT / "doc" / "experiments" / "iteration-027" / "v3" / "build_network.py"
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(builder),
                "--wp1",
                "--study",
                str(self.inputs.study),
                "--output-root",
                str(self.inputs.logbook),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise ValueError(
                f"Directed walking network preparation failed: {result.stderr.strip()[-1800:]}"
            )
        return self._network_result(result.stdout)

    @staticmethod
    def _network_result(output):
        import json

        return Path(json.loads(output)["artifact_path"])

    def _prepare_stage(self, stage, paths, request, *, a1_version=None):
        root = self.inputs.root
        if stage == "H":
            return Path(
                prepare_demand(
                    self.inputs.study,
                    boundaries=self.inputs.configured("boundaries"),
                    boundary_release=self.inputs.config["boundary_release"],
                    walking_rates=self.inputs.configured("walking_rates"),
                    output_root=root,
                )["artifact_path"]
            )
        if stage == "network":
            return self._build_network()
        if stage == "A1":
            if request["preparation"] == "reuse":
                if a1_version != REFERENCE_A1:
                    raise ValueError(f"The registered A1 {a1_version} is unavailable.")
                return self.inputs.import_reference()[0]
            return Path(
                prepare_candidates(
                    self.inputs.study,
                    paths["H"],
                    walking_network=paths["network"],
                    strategy="stratified",
                    max_destinations=20,
                    walk_limit_m=5000.0,
                    seed=42,
                    output_root=root,
                    retain_publication=True,
                )["artifact_path"]
            )
        if stage == "attractiveness":
            a1, _ = load_candidates(paths["A1"])
            network = paths.get("network") or self._network_for_a1(
                a1["provenance"]["walking_network"]["artifact_version"]
            )
            mapping, rates, full = rate_tables()
            return Path(
                prepare_attractiveness(
                    paths["A1"],
                    self.inputs.study,
                    mapping,
                    rates,
                    self.inputs.logbook,
                    mode="facility-based",
                    full_rate_table=full,
                    walking_network=network,
                )["artifact_path"]
            )
        if stage == "D":
            return Path(
                weight_candidates(
                    paths["A1"],
                    model="M4",
                    attractiveness_bundle=paths["attractiveness"],
                    output_root=root,
                )["artifact_path"]
            )
        profile, _ = self.inputs.profile(request["exposure_model"])
        return Path(
            prepare_exposure(
                paths["D"],
                model=E_MODELS[request["exposure_model"]],
                profile_package=profile,
                output_root=root,
            )["artifact_path"]
        )

    def _resume_a1_publication(self, checkpoint):
        name, version = checkpoint["staging"], checkpoint["version"]
        if (
            not name.startswith(".staging-")
            or Path(name).name != name
            or not VERSION.fullmatch(version)
        ):
            raise ValueError("Invalid A1 publication checkpoint.")
        collection = self.inputs.collection(CANDIDATES)
        staging = self.inputs.local(collection / name)
        final = collection / version
        if staging.parent != collection.resolve():
            raise ValueError("The staged A1 is outside the artifact collection.")
        if not final.exists():
            receipt = verify_artifact(staging)
            manifest, _ = read_manifest(staging)
            if receipt["version"] != version or manifest["type"] != CANDIDATES:
                raise ValueError("The staged A1 does not match the publication checkpoint.")
            publish_staged_directory(staging, final)
        verify_artifact(final)
        if staging.is_dir():
            rmtree(staging)
        return final

    def execute(self, run, store):
        request = run["request"]
        reuse = request["preparation"] == "reuse"
        stage_names = ("A1", "attractiveness", "D", "E") if reuse else tuple(COLLECTIONS)
        a1_version = run.get("a1_version", REFERENCE_A1) if reuse else None
        candidates = (
            self.inputs.resolve(request["exposure_model"], a1_version=a1_version) if reuse else {}
        )
        paths = {}
        pin = signature(
            {
                "study": self.inputs.study_hash,
                "config": {k: v for k, v in self.inputs.config.items() if k != "a1_version"},
                "facility_rules": [checksum(path) for path in rate_tables()],
            }
        )
        if run.setdefault("input_settings", pin) != pin:
            raise ValueError("Planning inputs changed after this run started. Start a new run.")
        if reuse and ("E" in candidates or "D" in candidates):
            first = "E" if "E" in candidates else "D"
            stage_names = stage_names[stage_names.index(first) :]
            for stage, version in candidates.items():
                if stage not in stage_names:
                    run["stages"][stage] = {"state": "reused", "artifact_version": version}
        run["state"] = "running"
        store.save(run)

        for stage in stage_names:
            old = run["stages"].get(stage) or {}
            identity = old.get("artifact_version") or candidates.get(stage)
            run["active_stage"] = stage
            run["stages"][stage] = {"state": "running"}
            store.save(run)
            saved = self.inputs.bundle(COLLECTIONS[stage], identity) if identity else None
            if saved:
                path = saved[0]
                verify_artifact(path)
            elif stage == "A1" and (checkpoint := run.get("a1_publication")):
                path = self._resume_a1_publication(checkpoint)
                run.pop("a1_publication")
            else:
                if stage == "H":
                    if problems := self._source_problems():
                        raise ValueError(" ".join(problems))
                try:
                    if stage == "A1" and reuse:
                        path = self._prepare_stage(stage, paths, request, a1_version=a1_version)
                    else:
                        path = self._prepare_stage(stage, paths, request)
                except PublicationBlocked as exc:
                    if stage == "A1" and not reuse:
                        run["a1_publication"] = {
                            "staging": exc.staging.name,
                            "version": exc.version,
                        }
                        store.save(run)
                    raise
            paths[stage] = path
            run["stages"][stage] = {
                "state": "reused" if saved else "complete",
                "artifact_version": path.name,
            }
            if stage == "A1" and reuse:
                manifest, _ = load_candidates(path)
                for kind, version in (
                    ("H", manifest["provenance"]["upstream"]["H"]["artifact_version"]),
                    ("network", manifest["provenance"]["walking_network"]["artifact_version"]),
                ):
                    run["stages"][kind] = {"state": "reused", "artifact_version": version}
            store.save(run)

        if not reuse:
            self.inputs.remember_source_a1(paths["A1"].name)

        def stage_progress(name, state, version=None):
            run["active_stage"] = name
            run["stages"][name] = {
                "state": state,
                **({"artifact_version": version} if version else {}),
            }
            store.save(run)

        exposure = load_exposure(paths["E"], study_sha256=self.inputs.study_hash)
        domain, mission, solver = self._flight_inputs(request)
        if request["approach"] == "O0":
            stage_progress("O", "running")
            result = optimize_routes(exposure, domain, mission, solver=solver)
            stage = {"artifact_version": save_optimization(result, self.inputs.logbook).name}
        else:
            scenario = mission["scenario"]
            budget = request["distance_budget_m"]
            playback = request["approach"] == "dynamic-weighted-sum"
            try:
                graph, expected, digest = self._accepted_graph(
                    mission, domain, exposure.manifest["version"], budget
                )
            except (ValueError, KeyError, OSError):
                prepared = prepare_mission_graph(
                    self.inputs.logbook,
                    domain,
                    mission,
                    budget,
                    exposure,
                    stage_progress,
                )
                stage_progress("O", "running")
                result = solve_generated_graph(
                    prepared,
                    exposure,
                    scenario["mission_start"],
                    scenario["speed_m_s"],
                    budget,
                    label_limit=request["label_limit"],
                    playback=playback,
                )
            else:
                stage_progress("A2", "reused", expected["graph_version"])
                stage_progress("screen", "reused", expected["graph_version"])
                stage_progress("O", "running")
                result = solve_saved_graph(
                    graph,
                    exposure.directory,
                    scenario["mission_start"],
                    scenario["speed_m_s"],
                    budget,
                    label_limit=request["label_limit"],
                    expected_mission=expected,
                    acceptance_sha256=digest,
                    playback=playback,
                )
                result["independent_mission_acceptance"] = True
            if playback:
                result = select_dynamic_weighted_route(result, mission, budget)
            stage = {}
        run.update(state="complete", active_stage=None, result=result)
        run["stages"]["O"] = {"state": "complete", **stage}
        store.save(run)


def select_dynamic_weighted_route(result, mission, budget):
    """Select one budget-feasible route from the arrival-aware search result."""
    distance_weight = stored_rational(mission["distance_weight"])
    exposure_weight = stored_rational(mission["exposure_weight"])
    distance_budget = stored_rational(budget)
    reference = stored_rational(REFERENCE_DENSITY)
    ranked = []
    for route in result["routes"]:
        distance, exposure = map(stored_rational, route["exact_objectives"])
        if distance <= distance_budget:
            score = distance_weight * distance + exposure_weight * exposure / reference
            ranked.append((score, distance, exposure, route))

    certified = result["optimizer_certified_exact_front"] and len(ranked) == len(result["routes"])
    if ranked:
        score, _, _, route = min(ranked, key=lambda item: item[:3])
        routes = [
            {**route, "weighted_score": str(Decimal(score.numerator) / Decimal(score.denominator))}
        ]
        status = "optimal" if certified else "best_found"
    else:
        routes = []
        if certified:
            status = "no_feasible_route"
        elif result["complete"]:
            status = "no_candidate"
        else:
            status = "search_limit_no_route"
    return {
        **result,
        "routes": routes,
        "weighted_sum": {
            "status": status,
            "distance_budget_m": str(budget),
            "distance_weight": mission["distance_weight"],
            "exposure_weight": mission["exposure_weight"],
            "reference_density_people_per_km2": REFERENCE_DENSITY,
        },
    }


def planning_geojson(run):
    result = run["result"]
    if run["request"]["approach"] == "O0":
        output = route_geojson(result)
    else:
        output = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": route["geometry"],
                    "properties": {key: value for key, value in route.items() if key != "geometry"},
                }
                for route in result["routes"]
            ],
            "metadata": {key: value for key, value in result.items() if key != "routes"},
        }
    output.setdefault("metadata", {})["planning_run"] = {
        key: run[key] for key in ("id", "dataset_id", "request", "stages")
    }
    return output
