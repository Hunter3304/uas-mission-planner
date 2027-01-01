"""Synthetic versioned graph, hash integrity and mission compatibility tests."""

import json
import os
import time
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace

import pytest
import test_restrictions as restrictions
from fastapi.testclient import TestClient
from shapely import STRtree, box
from test_full_horizon_graph import notice

from uas_planner.acquisition import arrival_aware_replay as replay
from uas_planner.acquisition.pedestrian_exposure import ExposureResult, load_exposure, save_exposure
from uas_planner.api.app import create_app
from uas_planner.cli import main
from uas_planner.core import regional_routing
from uas_planner.core.flight_exposure import screen_flight_graph
from uas_planner.core.full_horizon_graph import build_full_horizon_graph
from uas_planner.core.geodata import checksum, read_json, signature, write_json
from uas_planner.core.mid_profiles import window_metadata
from uas_planner.core.pedestrian_routing import PedestrianRouteCost
from uas_planner.flight.optimization import FlightDomain
from uas_planner.pedestrian.artifacts.exposure import COLLECTION as EXPOSURES
from uas_planner.planning import mission_graph
from uas_planner.planning.inputs import REFERENCE_A1, PlanningInputs
from uas_planner.planning.workflow import PlanningWorkflow
from uas_planner.storage.artifacts import bundle_reference
from uas_planner.storage.flight_graph_bundle import (
    COMPLETE_ROUTE,
    FULL_HORIZON,
    SEARCH_SNAPSHOT,
    load_flight_artifact,
    publish_full_horizon_graph,
    publish_route_assessment,
)
from uas_planner.storage.logbook import LogbookError, RouteLogbook

DEPARTURE = "2026-10-07T10:00:00+02:00"
SECOND = "2026-10-07T10:00:30+02:00"
BUDGET = 600


@pytest.fixture
def artifacts(tmp_path, monkeypatch):
    directory = tmp_path / "synthetic-study"
    directory.mkdir()
    scenario = restrictions.scenario.__wrapped__()
    scenario.pop("mission_end")
    template = restrictions.model.__wrapped__(scenario)
    region = template.boundary
    study_manifest = {**template.manifest, "test_fixture": "WP1.4 synthetic regional inputs"}
    write_json(directory / "study.json", study_manifest)
    study_sha = checksum(directory / "study.json")
    terrain = tmp_path / "synthetic-terrain"
    terrain.mkdir()
    terrain_manifest = {"fixture": "synthetic terrain"}
    write_json(terrain / "terrain.json", terrain_manifest)

    active_records = []

    def prepare(directory, config, **kwargs):
        config = deepcopy(config)
        model = restrictions.model.__wrapped__(config)
        model.records = deepcopy(active_records)
        model.tree = STRtree([item["geometry"] for item in model.records])
        model.root = Path(directory)
        model.manifest = study_manifest
        model.provenance = {
            "study_signature": signature(study_manifest),
            "terrain_signature": signature(terrain_manifest),
            "restrictions_rules_version": "synthetic-restrictions",
            "restriction_coverage": model.restriction_coverage,
            "scenario": config,
            "model_signature": signature(config),
        }
        return model

    monkeypatch.setattr(regional_routing, "RegionalConstraints", prepare)

    def exposure(density, *, by_window=None):
        model = {
            "stage": "E",
            "model_history": [{"stage": "E", "model": "E0"}],
            "study_sha256": study_sha,
            "grid_key": "synthetic",
            "crs": "EPSG:25832",
            "density_unit": "people/km2",
            "timezone": "Europe/Berlin",
        }
        cells = [
            {
                "cell_id": "synthetic",
                "geometry": region.buffer(1).wkb,
                "area_m2": region.buffer(1).area,
                "population": 0.0,
                "uncertain_path_shelter": density is None,
                "baseline_coverage_reason": "uncertain_path_shelter" if density is None else None,
            }
        ]
        estimates = {"10-13": density} if by_window is None else by_window
        windows = {
            key: {
                **window_metadata(key),
                "mean_people": [value],
                "ledger": {"budget": 0.0, "unallocated": 0.0},
            }
            for key, value in estimates.items()
        }
        return save_exposure(
            ExposureResult(model, cells, windows, {}, dict.fromkeys(estimates, 0.0), 0, 0, 0),
            tmp_path,
        )

    def build(budget, **overrides):
        return build_full_horizon_graph(
            directory,
            scenario,
            "a",
            "b",
            cell_m=100,
            maximum_distance_m=budget,
            planning_mode="conservative",
            **overrides,
        )

    graph = build(BUDGET, additional_departures=(SECOND,))
    assert graph.status == "ready"

    def publish(exposure_path=None, assessed=graph):
        screen = None
        if exposure_path is not None:
            scorer = PedestrianRouteCost(
                directory, "10-13", 0, exposure_bundle=load_exposure(exposure_path)
            )
            screen = screen_flight_graph(assessed.physical_graph, {"synthetic-10-13": scorer})
        return publish_full_horizon_graph(tmp_path, assessed, exposure_screen=screen)

    def snapshot(*, retain_route=True):
        explicit = {**scenario, "mission_end": "2026-10-07T10:00:22+02:00"}
        with RouteLogbook(tmp_path).record("synthetic-wp1.4", {"scenario": explicit}) as finish:
            result = regional_routing.plan_regional_route(
                directory,
                explicit,
                "a",
                "b",
                objective="distance",
                cell_m=100,
                planning_mode="conservative",
            )
            finish(result)
        path = tmp_path / ".logbuch" / "artifacts" / "flight-graphs" / result["graph_version"]
        return path, publish_route_assessment(tmp_path, result) if retain_route else None

    known = exposure(0.0)
    full = publish(known)
    return {
        "graph": graph,
        "known": known,
        "full": full,
        "publish": publish,
        "exposure": exposure,
        "snapshot": snapshot,
        "study": directory,
        "terrain": terrain,
        "build": build,
        "records": active_records,
        "template": template,
    }


def expectations(artifact, departure=DEPARTURE):
    mission = artifact.manifest["mission"]
    assessment = next(
        a for a in mission["assessments"] if a["required_interval"]["mission_start"] == departure
    )
    return {
        "graph_version": artifact.manifest["version"],
        "acceptance_schema_version": 1,
        "approved_departure": departure,
        **{
            key: deepcopy(mission[key])
            for key in (
                "assessment_identity",
                "duration_model",
                "endpoint_ids",
                "endpoints",
                "endpoint_overrides",
                "planning_mode",
                "source_identities",
            )
        },
        "restriction_evidence_identity": assessment["restriction_evidence_identity"],
    }


def solve(fixtures, **overrides):
    path = overrides.pop("path", fixtures["full"])
    exposure = overrides.pop("exposure", fixtures["known"])
    options = {
        "departure": DEPARTURE,
        "speed_m_s": 30,
        "distance_budget_m": BUDGET,
        "expected_mission": expectations(load_flight_artifact(fixtures["full"])),
        **overrides,
    }
    if options["expected_mission"] is not None:
        options.setdefault("acceptance_sha256", signature(options["expected_mission"]))
    return replay.solve_saved_graph(path, exposure, **options)


def test_versioned_export_reload_and_exact_budget(artifacts, tmp_path):
    artifact = load_flight_artifact(artifacts["full"], expected_version=artifacts["full"].name)
    assert artifact.scope == FULL_HORIZON and artifact.manifest["schema_version"] == 3
    mission = artifact.manifest["mission"]
    assert len(mission["assessments"]) == 2
    assert mission["maximum_distance_m"] == BUDGET
    assert mission["effective_duration_s"] == "20"
    assert artifact.manifest["implementation"]
    assert artifact.receipt["exposure"]["scorer_provenance"]["synthetic-10-13"][
        "artifact_version"
    ] == (artifacts["known"].name)
    outcome = solve(artifacts, duration_limit_s=20)
    assert outcome["modeled_constraint_coverage"]["verified"]
    assert outcome["operational_authorization"] == "not_established"
    assert outcome["complete"] and outcome["optimizer_certified_exact_front"]
    assert outcome["routes"][0]["exact_objectives"][1] == "0"
    reference = solve(artifacts, method="reference")
    assert reference["statistics"]["mode"] == "reference"
    assert reference["statistics"]["gate"]["enabled"]
    assert reference["modeled_constraint_coverage"]["verified"]
    assert not reference["optimizer_certified_exact_front"]
    second = solve(artifacts, departure=SECOND, expected_mission=expectations(artifact, SECOND))
    assert second["modeled_constraint_coverage"]["assessed_interval"]["mission_start"] == SECOND

    fixture_dir = os.environ.get("WP1_GRAPH_FIXTURE_DIR")
    if fixture_dir:
        target = Path(fixture_dir)
        snapshot, route = artifacts["snapshot"]()
        for name, path in {
            "full-horizon": artifacts["full"],
            "search-snapshot": snapshot,
            "complete-route": route,
            "exposure-zero": artifacts["known"],
            "study": artifacts["study"],
        }.items():
            copytree(path, target / name, dirs_exist_ok=True)
        receipt = expectations(artifact)
        write_json(target / "expected-mission.json", receipt)
        (target / "acceptance-pin.txt").write_text(signature(receipt) + "\n")
        write_json(target / "prospective-result.json", outcome)


def test_web_graph_registration_consumes_real_schema3_receipt(artifacts, tmp_path):
    artifact = load_flight_artifact(artifacts["full"])
    expected = expectations(artifact)
    receipt = tmp_path / "accepted-mission.json"
    write_json(receipt, expected)
    inputs = PlanningInputs(tmp_path, artifacts["study"])
    inputs.config["flight_graphs"] = [
        {
            "path": str(artifacts["full"].relative_to(tmp_path)),
            "acceptance": receipt.name,
            "acceptance_sha256": signature(expected),
        }
    ]
    adapter = PlanningWorkflow(inputs, None, None)
    domain = FlightDomain(artifacts["study"], artifacts["terrain"])
    scenario = artifact.manifest["mission"]["assessments"][0]["constraint_provenance"]["scenario"]
    mission = {
        "start_id": "a",
        "end_id": "b",
        "planning_mode": "conservative",
        "scenario": scenario,
    }
    path, approved, digest = adapter._accepted_graph(mission, domain, artifacts["known"].name)
    result = replay.solve_saved_graph(
        path,
        artifacts["known"],
        DEPARTURE,
        30,
        "600",
        expected_mission=approved,
        acceptance_sha256=digest,
    )
    assert result["modeled_constraint_coverage"]["verified"]
    assert result["routes"][0]["geometry"]["type"] == "LineString"
    with pytest.raises(ValueError, match="exposure version"):
        adapter._accepted_graph(mission, domain, "f" * 64)
    mission["scenario"] = {**scenario, "research_geometry": "derived"}
    with pytest.raises(ValueError, match="No accepted flight graph"):
        adapter._accepted_graph(mission, domain)
    mission["scenario"] = {**scenario, "agl_m": 120}
    with pytest.raises(ValueError, match="No accepted flight graph"):
        adapter._accepted_graph(mission, domain)


def test_web_builds_graph_then_searches_cross_window_without_acceptance(
    artifacts, tmp_path, monkeypatch
):
    study = artifacts["study"]
    exposure = artifacts["exposure"](0.0, by_window={"13-16": 1.0, "16-19": 2.0})
    inputs = PlanningInputs(tmp_path, study)
    copytree(exposure, inputs.collection(EXPOSURES) / exposure.name)
    monkeypatch.setattr(
        PlanningInputs,
        "resolve",
        lambda *_, **__: {
            "A1": REFERENCE_A1,
            "attractiveness": "a" * 64,
            "D": "d" * 64,
            "E": exposure.name,
        },
    )
    # These synthetic constraints are provided by the existing graph fixture.
    # Cache revalidation still goes through the real loader and rechecks the graph evidence.
    monkeypatch.setattr(mission_graph, "inspect_study", lambda _: read_json(study / "study.json"))
    monkeypatch.setattr(
        mission_graph, "TerrainSupport", lambda _: SimpleNamespace(close=lambda: None)
    )
    cache = inputs.logbook / "regional-planning-graphs"
    assert not cache.exists()
    scenario = restrictions.scenario.__wrapped__()
    scenario.pop("mission_end")
    scenario["mission_start"] = "2026-10-07T15:59:59+02:00"
    payload = {
        "approach": "arrival-aware",
        "distance_budget_m": str(BUDGET),
        "mission": {
            "start_id": "a",
            "end_id": "b",
            "terrain_id": artifacts["terrain"].name,
            "scenario": scenario,
            "planning_mode": "conservative",
            "cell_m": 100,
        },
    }
    with TestClient(create_app(tmp_path)) as client:
        base = f"/api/datasets/{study.name}/study/planning"
        preview = client.post(base + "/preview", json=payload).json()
        assert not preview["problems"]
        assert preview["flight_graph"]["action"] == "prepare"
        assert preview["flight_graph"]["windows"] == ["13-16", "16-19"]

        def wait_for_run():
            response = client.post(base + "/runs", json=payload)
            assert response.status_code == 202, response.text
            url = base + "/runs/" + response.json()["id"]
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                run = client.get(url).json()
                if run["state"] in {"complete", "failed"}:
                    return run, url
                time.sleep(0.05)
            raise AssertionError("The planning job did not finish.")

        run, url = wait_for_run()
        assert run["state"] == "complete", run
        assert [run["stages"][key]["state"] for key in ("A2", "screen", "O")] == ["complete"] * 3
        result = run["result"]
        assert result["modeled_constraint_coverage"]["verified"]
        assert not result["independent_mission_acceptance"]
        assert result["operational_authorization"] == "not_established"
        route = result["routes"][0]
        assert [row["window_id"] for row in route["traversed_windows"]] == ["13-16", "16-19"]
        assert route["traversed_windows"][0]["distance_m"] == 30
        crossing = route["window_crossings"][0]
        assert crossing["at"] == "2026-10-07T16:00:00+02:00"
        graph_dir = cache / "artifacts" / "flight-assessments"
        graph = load_flight_artifact(graph_dir / result["graph_version"])
        edge = graph.receipt["candidates"]["edges"][crossing["edge_id"]]
        assert 0 < crossing["edge_offset_m"] < edge["length_m"]
        area = artifacts["template"].boundary.buffer(1).area
        assert route["exposure_people_m_per_km2"] == pytest.approx(
            (30 + (route["distance_m"] - 30) * 2) * 1_000_000 / area
        )
        export = client.get(url + "/result.geojson").json()
        assert export["features"][0]["properties"]["window_crossings"] == route["window_crossings"]
        preview = client.post(base + "/preview", json=payload).json()
        assert preview["flight_graph"]["action"] == "reuse"
        repeat, _ = wait_for_run()
        assert repeat["state"] == "complete", repeat
        assert repeat["stages"]["A2"]["state"] == repeat["stages"]["screen"]["state"] == "reused"
        assert repeat["result"]["graph_version"] == result["graph_version"]


def test_snapshot_route_and_unmarked_legacy_remain_distinct(artifacts, tmp_path):
    snapshot, route = artifacts["snapshot"]()
    captured = load_flight_artifact(snapshot)
    assessment = load_flight_artifact(route)
    assert captured.scope == SEARCH_SNAPSHOT
    assert assessment.scope == COMPLETE_ROUTE
    assert assessment.manifest["search_snapshot_version"] == captured.manifest["version"]
    assert captured.manifest["assessed_interval"]["mission_end"] == "2026-10-07T10:00:22+02:00"
    with pytest.raises(ValueError, match="full-horizon"):
        solve(artifacts, path=snapshot)
    with pytest.raises(ValueError, match="full-horizon"):
        solve(artifacts, path=route)

    historical = tmp_path / "historical"
    copytree(snapshot, historical)
    manifest = read_json(historical / "manifest.json")
    for field in ("version", "assessment_scope", "assessed_interval"):
        manifest.pop(field)
    manifest["version"] = signature(manifest)
    write_json(historical / "manifest.json", manifest)
    result = solve(artifacts, path=historical, mode="legacy", expected_mission=None)
    assert result["complete"] and result["routes"]
    assert not result["modeled_constraint_coverage"]["verified"]
    assert not result["optimizer_certified_exact_front"]
    assert result["statistics"]["mode"] == "reference"


@pytest.mark.parametrize(
    ("overrides", "diagnostic"),
    [
        ({"distance_budget_m": 601}, "does not cover"),
        ({"speed_m_s": 29}, "does not cover"),
        ({"speed_m_s": 31}, "speed differs"),
        ({"departure": "2026-10-07T10:00:10+02:00"}, "declared assessment departures"),
        ({"departure": "2026-10-07T10:00:25+02:00"}, "declared assessment departures"),
        ({"departure": "2026-10-07T11:00:00+02:00"}, "declared assessment departures"),
        ({"duration_limit_s": 21}, "duration limit"),
        ({"duration_limit_s": 19}, "duration limit"),
    ],
)
def test_mission_mismatches_rejected_before_search(artifacts, monkeypatch, overrides, diagnostic):
    monkeypatch.setattr(replay, "search", lambda *a, **k: pytest.fail("search ran"))
    with pytest.raises(ValueError, match=diagnostic):
        solve(artifacts, **overrides)


@pytest.mark.parametrize(
    "key",
    [
        "graph_version",
        "endpoint_ids",
        "endpoints",
        "endpoint_overrides",
        "planning_mode",
        "duration_model",
        "study_signature",
        "terrain_signature",
        "restriction_evidence_identity",
        "restrictions_rules_version",
        "study_manifest_sha256",
    ],
)
def test_identity_mismatches_rejected(artifacts, key):
    expected = expectations(load_flight_artifact(artifacts["full"]))
    if key in expected["source_identities"]:
        expected["source_identities"][key] = "changed"
        diagnostic = "source_identities"
    else:
        expected[key] = "changed"
        diagnostic = key
    with pytest.raises(ValueError, match=diagnostic):
        solve(artifacts, expected_mission=expected)


def test_same_size_payload_corruption_at_consumption_and_publication(artifacts):
    path = artifacts["full"] / "assessment.json"
    payload = path.read_bytes()
    path.write_bytes(payload.replace(b'"candidates"', b'"Candidates"', 1))
    assert path.stat().st_size == len(payload)
    with pytest.raises(ValueError, match="payload checksum"):
        load_flight_artifact(artifacts["full"])
    with pytest.raises(LogbookError, match="payload checksum"):
        bundle_reference(path.parents[3], "flight-assessments", path.parent.name)
    with pytest.raises(LogbookError, match="payload checksum"):
        artifacts["publish"](artifacts["known"])


def test_inconsistent_manifest_and_undercovered_receipt(artifacts, tmp_path):
    graph = tmp_path / "changed-manifest"
    copytree(artifacts["full"], graph)
    path = graph / "manifest.json"
    manifest = read_json(path)
    manifest["implementation"] = "changed"
    write_json(path, manifest)
    with pytest.raises(ValueError, match="manifest identity"):
        load_flight_artifact(graph)

    # Rehash the false claim to test semantic validation independently of byte hashes.
    mission = manifest["mission"]
    mission["assessments"][0]["assessed_interval"]["mission_end"] = DEPARTURE
    mission.pop("assessment_identity")
    mission["assessment_identity"] = signature(mission)
    manifest.pop("version")
    manifest["version"] = signature(manifest)
    write_json(path, manifest)
    with pytest.raises(ValueError, match="insufficient full-horizon"):
        solve(artifacts, path=graph)


def test_missing_values_do_not_qualify_as_explicit_zero(artifacts, monkeypatch):
    unknown = artifacts["exposure"](None)
    full = artifacts["publish"](unknown)
    artifact = load_flight_artifact(full)
    decisions = artifact.receipt["exposure"]["edge_assessments"]
    assert all(not item["optimization_eligible"] for item in decisions.values())
    assert all(
        item["by_scorer"]["synthetic-10-13"]["geometric_support"] == "complete"
        and item["by_scorer"]["synthetic-10-13"]["values_available_on_support"] is False
        for item in decisions.values()
    )
    monkeypatch.setattr(replay, "search", lambda *a, **k: pytest.fail("search ran"))
    with pytest.raises(ValueError, match="disconnected after exposure screening"):
        solve(artifacts, path=full, exposure=unknown, expected_mission=expectations(artifact))
    with pytest.raises(ValueError, match="values are unavailable"):
        solve(artifacts, exposure=unknown)
    with pytest.raises(ValueError, match="does not bind this E bundle"):
        solve(artifacts, exposure=artifacts["exposure"](0.01))
    with pytest.raises(ValueError, match="requires a recorded exposure screen"):
        full = artifacts["publish"]()
        solve(artifacts, path=full, expected_mission=expectations(load_flight_artifact(full)))


def test_capped_search_distinguishes_completion_from_feasibility(artifacts):
    result = solve(artifacts, label_limit=1)
    assert result["modeled_constraint_coverage"]["verified"]
    assert not result["complete"] and not result["optimizer_certified_exact_front"]


def test_cli_prospective_expectations_and_explicit_legacy_mode(artifacts, tmp_path, capsys):
    snapshot, _ = artifacts["snapshot"](retain_route=False)
    expected_path = tmp_path / "expected.json"
    write_json(expected_path, expectations(load_flight_artifact(artifacts["full"])))

    def args(path):
        return [
            "study-pedestrian-arrival-aware",
            "--flight-graph",
            str(path),
            "--exposure-bundle",
            str(artifacts["known"]),
            "--departure",
            DEPARTURE,
            "--speed-m-s",
            "30",
            "--distance-budget-m",
            str(BUDGET),
        ]

    assert (
        main(
            args(artifacts["full"])
            + [
                "--mission-expectations",
                str(expected_path),
                "--acceptance-sha256",
                signature(read_json(expected_path)),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["modeled_constraint_coverage"]["verified"]
    assert main(args(snapshot)) == 1
    assert "full-horizon" in capsys.readouterr().err
    assert main(args(snapshot) + ["--mode", "legacy"]) == 0
    assert not json.loads(capsys.readouterr().out)["modeled_constraint_coverage"]["verified"]


def rehash_manifest(directory, manifest):
    manifest["version"] = signature({k: v for k, v in manifest.items() if k != "version"})
    write_json(directory / "manifest.json", manifest)


def test_horizon_extension_and_independent_anchor(artifacts, tmp_path, monkeypatch):
    item = notice(artifacts["template"], box(500192, 5800048, 500208, 5800052))
    item["properties"]["valid_from"] = "2026-10-07T10:00:22+02:00"
    artifacts["records"].append(item)
    short, actual = artifacts["build"](600), artifacts["build"](750)
    lost = [
        key
        for key, report in short.edge_assessments.items()
        if report["eligible"] and not actual.edge_assessments[key]["eligible"]
    ]
    assert lost
    assert any(
        item["source"] == "notice/late"
        for key in lost
        for item in actual.edge_assessments[key]["motion_by_interval"][0]["blocked"]
    )

    original = artifacts["publish"](artifacts["known"], short)
    accepted = expectations(load_flight_artifact(original))
    pin = signature(accepted)
    modified = tmp_path / "extension"
    copytree(original, modified)
    manifest = read_json(modified / "manifest.json")
    mission = manifest["mission"]
    mission.update(maximum_distance_m=750, effective_duration_s="25")
    assessment = mission["assessments"][0]
    for interval in (
        assessment["required_interval"],
        assessment["assessed_interval"],
        assessment["constraint_provenance"]["scenario"],
    ):
        interval["mission_end"] = "2026-10-07T10:00:25+02:00"
    mission["assessment_identity"] = signature(
        {k: v for k, v in mission.items() if k != "assessment_identity"}
    )
    rehash_manifest(modified, manifest)
    assert checksum(original / "assessment.json") == checksum(modified / "assessment.json")
    with pytest.raises(ValueError, match="Graph evaluation evidence"):
        load_flight_artifact(modified)

    # A genuinely re-evaluated graph has internally valid producer evidence.
    # It still needs its own independent approval.
    actual_path = artifacts["publish"](artifacts["known"], actual)
    self_derived = expectations(load_flight_artifact(actual_path))
    monkeypatch.setattr(replay, "search", lambda *a, **k: pytest.fail("search ran"))
    with pytest.raises(ValueError, match="receipt digest missing"):
        solve(artifacts, path=actual_path, expected_mission=self_derived, acceptance_sha256=None)
    with pytest.raises(ValueError, match="receipt digest missing or mismatched"):
        solve(artifacts, path=actual_path, expected_mission=self_derived, acceptance_sha256=pin)
    with pytest.raises(ValueError, match="mismatch: graph_version"):
        solve(artifacts, path=actual_path, expected_mission=accepted, acceptance_sha256=pin)


@pytest.mark.parametrize("equal_length", [False, True])
def test_route_geometry_substitution_rejected_at_both_boundaries(artifacts, tmp_path, equal_length):
    from pyproj import Transformer

    _, route = artifacts["snapshot"]()
    altered = read_json(route / "assessment.json")
    points = altered["geometry"]["coordinates"]
    if equal_length:
        forward = Transformer.from_crs(4326, 25832, always_xy=True).transform
        inverse = Transformer.from_crs(25832, 4326, always_xy=True).transform
        metric = [forward(*point) for point in points]
        (x0, y0), (xn, yn) = metric[0], metric[-1]
        dx, dy = xn - x0, yn - y0
        for i, (x, y) in enumerate(metric[1:-1], 1):
            t = ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)
            points[i] = list(inverse(2 * (x0 + t * dx) - x, 2 * (y0 + t * dy) - y))
        assert points != read_json(route / "assessment.json")["geometry"]["coordinates"]
    else:
        points.insert(1, [9.01, 52.36])
    message = "differs from evaluated" if equal_length else "geometry, length"
    with pytest.raises(ValueError, match=message):
        publish_route_assessment(tmp_path, altered)
    changed = tmp_path / "altered-route"
    copytree(route, changed)
    write_json(changed / "assessment.json", altered)
    manifest = read_json(changed / "manifest.json")
    payload = changed / "assessment.json"
    manifest["files"]["assessment.json"] = {
        "bytes": payload.stat().st_size,
        "sha256": checksum(payload),
    }
    rehash_manifest(changed, manifest)
    with pytest.raises(ValueError, match=message):
        load_flight_artifact(changed)


@pytest.mark.parametrize(
    ("budget", "status"),
    [
        ("354.95091557091087", "no_admissible_route"),
        ("354.95091557091088", "ready"),
        ("354.95091557091089", "ready"),
    ],
)
def test_exact_physical_budget_boundary(artifacts, budget, status):
    from fractions import Fraction

    graph = artifacts["build"](budget, start_coordinate=[9.000367052564394, 52.35231619389875])
    assert Fraction(graph.provenance["shortest_distance_exact_m"]) == Fraction("354.95091557091088")
    assert graph.status == status


def test_preserved_schema2_fixtures_are_read_only_evidence():
    preserved = Path(__file__).resolve().parents[2] / "doc/audits/wp1-verification/wp1.4/fixtures"
    if not preserved.is_dir():
        pytest.skip("Preserved worktree evidence is unavailable in this checkout.")
    from fractions import Fraction

    from uas_planner.acquisition.flight_graph_compatibility import verify_graph_mission

    route = load_flight_artifact(preserved / "complete-route")
    assert route.scope == "legacy_route_record"
    graph = load_flight_artifact(preserved / "full-horizon")
    with pytest.raises(ValueError, match="requires schema 3"):
        verify_graph_mission(
            graph,
            DEPARTURE,
            Fraction(30),
            Fraction(600),
            duration_limit_s=None,
            expected=None,
        )
