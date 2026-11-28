"""Run or resume the pinned one-day Hannover pedestrian exposure benchmark."""

import argparse
import csv
import json
import platform
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
from itertools import pairwise, product
from math import fsum, isclose
from pathlib import Path
from statistics import median

from fastapi.testclient import TestClient
from uas_planner.api.app import create_app
from uas_planner.cli import _quiet_native_logs
from uas_planner.core.experiment import checksum
from uas_planner.core.mid_profiles import departure_window
from uas_planner.core.pedestrian_routing import PedestrianRouteCost
from uas_planner.storage.logbook import (
    RouteLogbook,
    atomic_text,
    code_version,
    data_root,
    export_batch,
)

STUDY = "hannover-part1-v4"
TERRAIN = "hannover-part2-terrain-v1"
EXPOSURE_FILE = f".pedestrian-exposure/{STUDY}.json"
ENDPOINT = f"/api/datasets/{STUDY}/study/route"
DATE = "2026-10-07"
DEPARTURES = {
    "05-08": "06:30",
    "08-10": "09:00",
    "10-13": "11:30",
    "13-16": "14:30",
    "16-19": "17:30",
    "19-22": "20:30",
    "22-05": "23:30",
}
BUDGETS = {"astar": 30, "dijkstra": 30, "abitstar": 60}
SCENARIO = {
    "timezone": "Europe/Berlin",
    "agl_m": 100,
    "speed_m_s": 30,
    "clearance_m": 0,
    "vertical_clearance_m": 0,
    "scenario": "civil",
    "building_unknown_height": "unresolved",
    "zone_assessments": {},
    "research_geometry": "derived",
    "research_height_m": 30,
    "research_geometry_buffer_m": 20,
    "vertical_reference_policy": "nhn_as_msl_assumption",
    "nhn_msl_offset_m": 0,
    "nhn_msl_uncertainty_m": 0,
}
CONTROLS = {
    "start_id": "mhh",
    "end_id": "limbach-lehrte",
    "terrain_id": TERRAIN,
    "duration_mode": "automatic",
    "objective": "pedestrian_exposure",
    "planning_mode": "research",
    "cell_m": 500,
    "corridor_margin_m": 1000,
}


def build_cases(smoke):
    cases = {}
    for (window, clock), tick, (algorithm, budget) in product(
        DEPARTURES.items(), range(11), BUDGETS.items()
    ):
        if smoke and (window, tick) != ("10-13", 9):
            continue
        departure = f"{DATE}T{clock}:00+02:00"
        if departure_window(departure) != window:
            raise ValueError(
                f"Benchmark timestamp {departure} does not select {window}."
            )
        case_id = f"{window}.e{tick:02d}.{algorithm}"
        cases[case_id] = {
            **CONTROLS,
            "scenario": {**SCENARIO, "mission_start": departure},
            "algorithm": algorithm,
            "time_budget_s": budget,
            "distance_weight": (10 - tick) / 10,
            "exposure_weight": tick / 10,
        }
    if len(cases) != (3 if smoke else 231):
        raise ValueError("Unexpected number of benchmark cases.")
    return cases


def write_json(path, contents):
    with atomic_text(path) as stream:
        json.dump(contents, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def pin_configuration(root, logbook, batch_id, cases, smoke):
    source_files = (f"{STUDY}/study.json", f"{TERRAIN}/terrain.json", EXPOSURE_FILE)
    manifest = {
        "experiment_id": batch_id,
        "smoke": smoke,
        "study_id": STUDY,
        "endpoint": ENDPOINT,
        "planned_cases": len(cases),
        "case_order": list(cases),
        "requests": cases,
        "files_sha256": {name: checksum(root / name) for name in source_files},
        "code_version": code_version(),
        "benchmark_sha256": sha256(
            Path(__file__).read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest(),
        "environment": {
            "host": platform.node(),
            "platform": platform.platform(),
            "python": platform.python_version(),
            "packages": {
                name: version(name)
                for name in ("ompl", "shapely", "pyproj", "rasterio")
            },
        },
    }
    path = logbook.path.parent / "experiments" / f"{batch_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != manifest:
            raise ValueError(f"Pinned benchmark inputs have changed for {batch_id}.")
    else:
        write_json(path, manifest)
    return manifest


def final_rows(records, cases):
    completed = {}
    for row in records:
        case_id = row["case_id"]
        if case_id not in cases:
            raise ValueError(f"Unexpected case {case_id} in the benchmark logbook.")
        if row["finished_at_utc"] and row["status"] != "interrupted":
            completed[case_id] = row
    return completed


def run_cases(root, logbook, manifest, cases):
    batch_id = manifest["experiment_id"]
    completed = final_rows(logbook.records(batch_id), cases)
    print(
        f"{batch_id}: {len(completed)}/{len(cases)} cases already complete", flush=True
    )
    with TestClient(create_app(root), raise_server_exceptions=False) as client:
        for index, (case_id, request) in enumerate(cases.items(), 1):
            if case_id in completed:
                continue
            print(f"{index}/{len(cases)} starting {case_id}", flush=True)
            response = client.post(
                ENDPOINT,
                json=request,
                headers={
                    "X-UAS-Experiment-ID": batch_id,
                    "X-UAS-Case-ID": case_id,
                },
            )
            if response.status_code != 200:
                raise RuntimeError(
                    f"{case_id}: HTTP {response.status_code}: {response.text}"
                )
            result = response.json()
            print(
                f"{index}/{len(cases)} {case_id} {result['status']} {result['runtime_ms']:.0f} ms",
                flush=True,
            )
    records = logbook.records(batch_id)
    completed = final_rows(records, cases)
    if len(completed) != len(cases):
        raise ValueError(f"Saved {len(completed)} of {len(cases)} planned cases.")
    return records, completed


def require_close(actual, expected, context):
    if not isclose(actual, expected, rel_tol=1e-8, abs_tol=1e-5):
        raise ValueError(f"{context}: {actual} differs from {expected}.")


def check_success(root, cases, completed):
    sampled = set()
    window_model = None
    for case_id, request in cases.items():
        row = completed[case_id]
        if row["status"] != "success":
            continue
        result = row["result"]
        departure = request["scenario"]["mission_start"]
        exposure = result["pedestrian_exposure"]
        window = exposure["window"]["id"]
        timing = result["timing"]
        if (
            window != departure_window(departure)
            or exposure["assessment"] != "assessed"
            or not result["independent_validation"]
            or timing["departure"] != departure
            or timing["passes"][-1]["complete_interval_state"] != "permitted"
            or timing["assessed_interval"]["mission_end"] != timing["estimated_arrival"]
        ):
            raise ValueError(f"{case_id}: invalid exposure or flight assessment.")
        length, exposure_m = result["length_m"], result["pedestrian_exposure_m"]
        require_close(result["cruise_time_s"], length / SCENARIO["speed_m_s"], case_id)
        require_close(
            result["objective_cost"],
            request["distance_weight"] * length
            + request["exposure_weight"] * exposure_m,
            case_id,
        )
        sample = (window, request["algorithm"])
        if sample not in sampled:
            if (
                window_model is None
                or window_model.provenance["window"]["id"] != window
            ):
                window_model = PedestrianRouteCost(
                    root / STUDY, window, SCENARIO["clearance_m"]
                )
            coordinates = result["geometry"]["coordinates"]
            segments = [window_model.evaluate([a, b]) for a, b in pairwise(coordinates)]
            if any(segment["assessment"] != "assessed" for segment in segments):
                raise ValueError(
                    f"{case_id}: sample contains an unassessed exposure segment."
                )
            require_close(length, fsum(s["length_m"] for s in segments), case_id)
            require_close(
                exposure_m, fsum(s["pedestrian_exposure_m"] for s in segments), case_id
            )
            sampled.add(sample)
    return len(sampled)


def summarize(cases, completed):
    algorithms = {}
    for algorithm in BUDGETS:
        rows = [
            completed[key]
            for key, request in cases.items()
            if request["algorithm"] == algorithm
        ]
        successes = [row["result"] for row in rows if row["status"] == "success"]
        fields = (
            "length_m",
            "pedestrian_exposure_m",
            "cruise_time_s",
            "planner_ms",
            "runtime_ms",
        )
        algorithms[algorithm] = {
            "statuses": dict(Counter(row["status"] for row in rows)),
            "successful_metrics": {
                field: {
                    "min": min(values),
                    "median": median(values),
                    "max": max(values),
                }
                for field in fields
                if (values := [result[field] for result in successes])
            },
        }
    compared = matched = 0
    for case_id in cases:
        if not case_id.endswith(".astar"):
            continue
        a = completed[case_id]["result"] or {}
        d = completed[case_id.removesuffix(".astar") + ".dijkstra"]["result"] or {}
        if (
            a.get("status") == d.get("status") == "success"
            and a["search_regions"] == d["search_regions"]
        ):
            compared += 1
            matched += isclose(
                a["objective_cost"], d["objective_cost"], rel_tol=1e-8, abs_tol=1e-5
            )
    return {
        "algorithms": algorithms,
        "graph_cost_compared": compared,
        "graph_cost_matches": matched,
    }


def check_exports(output, records):
    with (output / "runs.csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_ids = [row["run_id"] for row in csv.DictReader(stream)]
    features = json.loads((output / "routes.geojson").read_text(encoding="utf-8"))[
        "features"
    ]
    if csv_ids != [row["run_id"] for row in records] or [f["id"] for f in features] != [
        row["run_id"] for row in records if row["status"] == "success"
    ]:
        raise ValueError(
            "The exported runs or successful route IDs do not match the logbook."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run the three smoke cases in a separate batch",
    )
    args = parser.parse_args()
    root = data_root(args.data_dir)
    batch_id = "iteration-018-smoke" if args.smoke else "iteration-018-baseline"
    logbook = RouteLogbook(root)
    cases = build_cases(args.smoke)
    _quiet_native_logs()
    manifest = pin_configuration(root, logbook, batch_id, cases, args.smoke)
    records, completed = run_cases(root, logbook, manifest, cases)
    sampled = check_success(root, cases, completed)
    if args.smoke and sampled != 3:
        raise ValueError(
            "Expected one validated route for each planner in the smoke batch."
        )
    summary = summarize(cases, completed)
    exported = export_batch(logbook, batch_id, args.output)
    check_exports(args.output, records)
    write_json(
        args.output / "experiment.json",
        {
            **manifest,
            "summary": summary,
            "validated_exposure_samples": sampled,
            "logged_attempts": len(records),
            "completed_cases": len(completed),
            "exported_sha256": {
                name: checksum(args.output / name)
                for name in ("runs.csv", "routes.geojson")
            },
        },
    )
    print(json.dumps({**exported, **summary}), flush=True)


if __name__ == "__main__":
    main()
