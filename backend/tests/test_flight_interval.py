"""Automatic arrival is checked against actual complete-flight restrictions."""

import json
from copy import deepcopy
from datetime import datetime, timedelta
from importlib.util import find_spec

import pytest
import test_restrictions as restriction_fixtures
from fastapi.testclient import TestClient
from shapely.geometry import box, mapping
from shapely.strtree import STRtree
from test_restrictions import assessment

from uas_planner.acquisition import pedestrian
from uas_planner.api.app import create_app
from uas_planner.cli import main
from uas_planner.core import flight_interval as flight
from uas_planner.core import regional
from uas_planner.core import regional_routing as routing
from uas_planner.core.geodata import checksum, signature
from uas_planner.core.regional import validate_scenario
from uas_planner.core.routing import route_geojson


@pytest.fixture
def scenario():
    return restriction_fixtures.scenario.__wrapped__()


@pytest.fixture
def model(scenario):
    return restriction_fixtures.model.__wrapped__(scenario)


@pytest.fixture
def automatic(model, monkeypatch):
    model.manifest["config"]["bounds"] = {"west": 9, "south": 52, "east": 10, "north": 53}
    model.manifest["sources"] = {"dipul": {"responses": []}}
    counts = {"prepare": 0, "close": 0}
    model.terrain.close = lambda: counts.update(close=counts["close"] + 1)

    def prepare(directory, scenario, **kwargs):
        counts["prepare"] += 1
        model.scenario = validate_scenario(deepcopy(scenario))
        model.provenance["scenario"] = model.scenario
        return model

    monkeypatch.setattr(routing, "RegionalConstraints", prepare)
    monkeypatch.setattr(regional, "RegionalConstraints", prepare)
    monkeypatch.setattr(
        flight,
        "provisional_scenario",
        lambda directory, scenario, a, b, **kw: flight.seed_interval(
            scenario, model.manifest["config"]["locations"], a, b, **kw
        ),
    )

    def run(**overrides):
        scenario = deepcopy(model.scenario)
        scenario.pop("mission_end")
        return routing.plan_regional_route(
            overrides.pop("directory", "unused"),
            scenario,
            "a",
            overrides.pop("end_id", "b"),
            duration_mode="automatic",
            objective=overrides.pop("objective", "distance"),
            planning_mode=overrides.pop("planning_mode", "conservative"),
            cell_m=50,
            **overrides,
        )

    return model, counts, run


@pytest.mark.parametrize(
    "start,seconds,end",
    [
        ("2026-10-07T10:00:00+02:00", 3600 / 30, "2026-10-07T10:02:00+02:00"),
        ("2026-10-07T23:59:59+02:00", 2.25, "2026-10-08T00:00:01.250000+02:00"),
        ("2026-03-29T01:59:59+01:00", 2, "2026-03-29T03:00:01+02:00"),
        ("2026-10-25T01:59:59+02:00", 3602, "2026-10-25T02:00:01+01:00"),
        ("2026-10-07T10:00:00+02:00", 1 / 30, "2026-10-07T10:00:00.033334+02:00"),
    ],
)
def test_elapsed_utc_time_fractional_midnight_and_dst(start, seconds, end):
    assert flight.timestamp_after({"mission_start": start}, seconds) == end


def test_automatic_route_keeps_one_pedestrian_snapshot_across_passes(
    automatic, monkeypatch, tmp_path
):
    _, _, run = automatic
    study = tmp_path / "hannover"
    study.mkdir()
    manifest = study / "study.json"
    manifest.write_text("{}", encoding="utf-8")
    path = pedestrian.product_path(study)
    window = "10-13"

    def publish(people):
        pedestrian.write_product(
            path,
            {
                "version": pedestrian.MODEL_VERSION,
                "study_sha256": checksum(manifest),
                "input_kind": "mid-public",
                "display_max_people": people,
                "cells": [
                    {"id": "test-cell", "area_m2": 10_000, "geometry": mapping(box(8, 51, 11, 54))}
                ],
                "windows": {window: {"mean_people": [people]}},
            },
        )
        return f"{checksum(path)}:{window}"

    original_identity = publish(1)
    pass_method = "_plan" if hasattr(routing.RegionalPlanner, "_plan") else "plan"
    original_plan = getattr(routing.RegionalPlanner, pass_method)
    identities = []

    def publish_between_passes(planner, *args, **controls):
        result = original_plan(planner, *args, **controls)
        assert result["status"] == "success", result
        identities.append(result["pedestrian_exposure"]["layer_identity"])
        if len(identities) == 1:
            publish(2)
            check = planner.check

            def recheck(*args, **options):
                monkeypatch.setattr(planner, "check", check)
                return {"state": "blocked"}

            monkeypatch.setattr(planner, "check", recheck)
        return result

    monkeypatch.setattr(routing.RegionalPlanner, pass_method, publish_between_passes)
    result = run(directory=study, end_id="a", objective="pedestrian_exposure")
    assert result["status"] == "success", result
    assert identities == [original_identity, original_identity]
    assert result["pedestrian_exposure"]["layer_identity"] == original_identity

    next_result = run(directory=study, end_id="a", objective="pedestrian_exposure")
    assert next_result["pedestrian_exposure"]["layer_identity"] == f"{checksum(path)}:{window}"


def test_actual_detour_expands_interval_without_reloading_or_second_search(automatic):
    model, counts, run = automatic
    result = run()
    assert result["status"] == "success" and result["independent_validation"]
    timing = result["timing"]
    assert result["length_m"] > 350
    assert timing["assessment_scope"] == "complete_route"
    assert timing["cruise_time_s"] == pytest.approx(result["length_m"] / 30)
    assert datetime.fromisoformat(timing["estimated_arrival"]) > datetime.fromisoformat(
        timing["provisional_interval"]["mission_end"]
    )
    assert timing["estimated_arrival"] == result["mission"]["mission_end"]
    assert timing["assessed_interval"] == result["restriction_report"]["assessed_interval"]
    assert (
        timing["assessed_interval"]["mission_end"]
        == result["provenance"]["scenario"]["mission_end"]
    )
    assert len(timing["passes"]) == 1 and counts == {"prepare": 1, "close": 1}
    assert route_geojson(result)["metadata"]["timing"] == timing
    assert result["prepared_identity"] == signature(
        {
            "provenance": result["provenance"],
            "controls": result["controls"],
            "endpoints": {key: result[key] for key in ("start", "end")},
        }
    )


EXPLICIT_CONTROLS = {"objective": "distance", "planning_mode": "conservative", "cell_m": 50}


def assert_insufficient(result, assessed_end, required_end):
    assert result["status"] == "insufficient_assessment_interval"
    assert result["independent_validation"] is False
    assert result.get("geometry") is result["length_m"] is None
    assert not result["exact"] and result["solution_kind"] == "none"
    timing = result["timing"]
    assert timing["assessment_scope"] == "interval_only"
    assert timing["assessed_interval"]["mission_end"] == assessed_end
    assert timing["estimated_arrival"] == required_end


def check_original_explicit_fixture(model):
    end = "2026-10-07T10:00:10+02:00"
    result = routing.plan_regional_route(
        "unused", {**model.scenario, "mission_end": end}, "a", "b", **EXPLICIT_CONTROLS
    )
    assert_insufficient(result, end, "2026-10-07T10:00:14.428091+02:00")


@pytest.mark.parametrize("offset_us", [-2_000_000, -1, 0, 1, 2_000_000])
def test_direct_planner_requires_arrival_coverage(automatic, offset_us):
    model, _, run = automatic
    required_end = run()["timing"]["estimated_arrival"]
    scenario = {
        **model.scenario,
        "mission_end": (
            datetime.fromisoformat(required_end) + timedelta(microseconds=offset_us)
        ).isoformat(),
    }
    planner = routing.RegionalPlanner("unused", scenario)
    result = planner.plan("a", "b", **EXPLICIT_CONTROLS)
    if offset_us < 0:
        assert_insufficient(result, scenario["mission_end"], required_end)
    else:
        assert result["status"] == "success" and result["independent_validation"]
        assert result["timing"]["assessment_scope"] == "complete_route"
        assert result["timing"]["estimated_arrival"] == required_end


def test_provisional_candidate_is_distinct_from_validated_route(automatic):
    model, _, _ = automatic
    departure = {k: v for k, v in model.scenario.items() if k != "mission_end"}
    seed = flight.seed_interval(departure, model.manifest["config"]["locations"], "a", "b")
    planner = routing.RegionalPlanner("unused", seed)
    candidate = planner._plan("a", "b", provisional=True, **EXPLICIT_CONTROLS)
    assert candidate["status"] == "success" and candidate["geometry"] is not None
    assert candidate["independent_validation"] is False
    assert candidate["timing"]["assessment_scope"] == "provisional"


def test_api_default_duration_and_cli_reject_short_intervals(
    automatic, tmp_path, monkeypatch, capsys
):
    model, _, _ = automatic
    case = tmp_path / "case"
    case.mkdir()
    monkeypatch.setenv("UAS_DATA_DIR", str(tmp_path))
    end = "2026-10-07T10:00:10+02:00"
    required = "2026-10-07T10:00:14.428091+02:00"
    scenario = {**model.scenario, "mission_end": end}
    with TestClient(create_app(tmp_path)) as client:
        response = client.post(
            "/api/datasets/case/study/route",
            json={
                "scenario": scenario,
                "start_id": "a",
                "end_id": "b",
                "export": True,
                **EXPLICIT_CONTROLS,
            },
        )
        assert response.status_code == 200
        assert response.json()["features"] == []
        assert_insufficient(response.json()["metadata"], end, required)

    scenario_file = tmp_path / "scenario.json"
    scenario_file.write_text(json.dumps(scenario))
    assert (
        main(
            [
                "study-route",
                str(case),
                "--scenario",
                str(scenario_file),
                "--start-id",
                "a",
                "--end-id",
                "b",
                "--cell-m",
                "50",
                "--objective",
                "distance",
                "--planning-mode",
                "conservative",
            ]
        )
        == 0
    )
    assert_insufficient(json.loads(capsys.readouterr().out), end, required)


def test_admissible_horizon_and_containment_across_dst_fold():
    departure = {"mission_start": "2026-10-25T02:59:59+02:00", "speed_m_s": 30}
    required = flight.admissible_interval(departure, maximum_distance_m=60, maximum_duration_s=3)
    assert required["mission_end"] == "2026-10-25T02:00:01+01:00"
    assert required == flight.route_interval(departure, 60)
    assessed = {
        "mission_start": "2026-10-25T00:59:59+00:00",
        "mission_end": "2026-10-25T01:00:01+00:00",
    }
    assert flight.interval_contains(assessed, required)
    assert not flight.interval_contains(
        {**assessed, "mission_end": "2026-10-25T01:00:00.999999+00:00"}, required
    )
    assert not flight.interval_contains(
        {**assessed, "mission_start": "2026-10-25T00:59:59.000001+00:00"}, required
    )
    assert (
        flight.admissible_interval(departure, maximum_distance_m=60, maximum_duration_s=1)[
            "mission_end"
        ]
        == "2026-10-25T02:00:00+01:00"
    )
    with pytest.raises(ValueError, match="physical distance or duration"):
        flight.admissible_interval(departure)


def test_notice_activating_during_detour_rejects_candidate(automatic):
    model, counts, run = automatic
    notice = deepcopy(model.records[0])
    notice.update(
        source="notice/soon",
        geometry=model.boundary,
        reviewed_notice=True,
        notice_state="prohibited",
        evidence="Synthetic reviewed notice",
    )
    notice["properties"].update(
        valid_from="2026-10-07T10:00:12+02:00", valid_until="2026-10-07T11:00:00+02:00"
    )
    model.records.append(notice)
    model.tree = STRtree([r["geometry"] for r in model.records])
    check_original_explicit_fixture(model)
    assert counts == {"prepare": 1, "close": 1}
    result = run()
    assert result["status"] != "success"
    assert result["timing"]["passes"][0]["complete_interval_state"] == "blocked"
    assert result["geometry"] is result["timing"]["estimated_arrival"] is None
    assert counts == {"prepare": 2, "close": 2}


def test_evidence_expiring_during_flight_cannot_retain_permission(automatic):
    model, counts, run = automatic
    zone = model.records[0]
    obstacle = {
        **deepcopy(zone),
        "source": "way/999",
        "category": "building_obstacle",
        "state": "blocked",
        "height_m": 150,
    }
    zone["geometry"] = model.boundary
    consent = assessment()
    consent["valid_until"] = "2026-10-07T10:00:12+02:00"
    model.scenario["zone_assessments"] = {zone["source"]: consent}
    model.records.append(obstacle)
    model.tree = STRtree([r["geometry"] for r in model.records])
    check_original_explicit_fixture(model)
    assert counts == {"prepare": 1, "close": 1}
    result = run()
    assert result["status"] != "success"
    assert result["timing"]["passes"][0]["complete_interval_state"] == "blocked"
    assert result["length_m"] is result["cruise_time_s"] is None
    assert counts == {"prepare": 2, "close": 2}


def test_zero_length_is_instantaneous_but_endpoint_is_checked(automatic):
    model, _, run = automatic
    result = run(end_id="a")
    assert result["status"] == "success" and result["length_m"] == 0
    timing = result["timing"]
    assert timing["estimated_arrival"] == timing["departure"]
    assert timing["cruise_time_s"] == 0 and "one-microsecond" in timing["zero_duration_rule"]
    assert datetime.fromisoformat(
        timing["assessed_interval"]["mission_end"]
    ) > datetime.fromisoformat(timing["departure"])
    model.records[0]["geometry"] = model.boundary
    model.tree = STRtree([model.boundary])
    assert run(end_id="a")["status"] == "invalid_endpoint"


@pytest.mark.parametrize(
    "algorithm",
    [
        "astar",
        "dijkstra",
        pytest.param(
            "abitstar",
            marks=pytest.mark.skipif(find_spec("ompl") is None, reason="Optional OMPL absent"),
        ),
    ],
)
def test_automatic_native_and_graph_compatibility(automatic, algorithm):
    _, _, run = automatic
    result = run(algorithm=algorithm, time_budget_s=1, planning_mode="research")
    if algorithm == "abitstar" and result["status"] == "timeout":
        assert result["geometry"] is result["timing"]["estimated_arrival"] is None
        return
    assert result["status"] == "success"
    assert result["timing"]["cruise_time_s"] == pytest.approx(result["length_m"] / 30)


@pytest.mark.skipif(find_spec("ompl") is None, reason="Optional OMPL absent")
def test_automatic_repeated_native_requests_record_effective_seed(automatic):
    _, counts, run = automatic
    for seed in (42, None, 42):
        result = run(end_id="a", algorithm="abitstar", time_budget_s=0.5, random_seed=seed)
        assert result["status"] == "success", result.get("message")
        assert result["independent_validation"]
        randomness = result["randomness"]
        assert randomness["requested_seed"] == seed
        assert randomness["applied_seed"] == randomness["selected_seed"]
        assert randomness["status"] == "applied"
    assert counts == {"prepare": 3, "close": 3}


@pytest.mark.parametrize(
    ("algorithm", "objective", "budget"),
    [
        ("astar", "distance", 1),
        ("abitstar", "pedestrian_exposure", 120),
    ],
)
def test_bounded_nonconvergence_and_one_shared_search_budget(
    automatic, monkeypatch, algorithm, objective, budget
):
    model, _, run = automatic
    budgets = []

    def candidate(self, a, b, **controls):
        budgets.append(controls["time_budget_s"])
        return {
            "status": "success",
            "length_m": 1000 * len(budgets),
            "planner_ms": 200,
            "preparation_ms": 0,
            "geometry": {"type": "LineString", "coordinates": [[9, 52], [9.01, 52]]},
        }

    monkeypatch.setattr(routing.RegionalPlanner, "_plan", candidate)
    monkeypatch.setattr(routing.RegionalPlanner, "check", lambda *a, **kw: {"state": "blocked"})
    result = run(algorithm=algorithm, objective=objective, time_budget_s=budget)
    assert result["status"] == "duration_unstable" and len(budgets) == 3
    assert budgets == pytest.approx([budget, budget - 0.2, budget - 0.4])
    assert result["geometry"] is result["timing"]["estimated_arrival"] is None


def test_search_budget_limits_for_automatic_requests(automatic):
    _, _, run = automatic
    with pytest.raises(ValueError, match="120 seconds"):
        run(algorithm="abitstar", objective="pedestrian_exposure", time_budget_s=121)
    with pytest.raises(ValueError, match="60 seconds"):
        run(algorithm="dijkstra", objective="pedestrian_exposure", time_budget_s=120)


def test_shared_request_deadline_releases_terrain(automatic, monkeypatch):
    _, counts, run = automatic
    monkeypatch.setattr(flight, "REQUEST_SECONDS", 0)
    result = run()
    assert result["status"] == "duration_resource_limit"
    assert result["timing"]["estimated_arrival"] is None
    assert counts["close"] == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"speed_m_s": 0},
        {"speed_m_s": -30},
        {"speed_m_s": 36},
        {"speed_m_s": True},
        {"mission_start": "2026-03-29T02:30:00+01:00"},
        {"mission_start": "2026-10-07T10:00:00"},
    ],
)
def test_invalid_automatic_inputs_are_rejected(automatic, changes):
    model, _, run = automatic
    model.scenario.update(changes)
    with pytest.raises(ValueError):
        run()


def test_auto_api_and_explicit_compatibility(automatic, tmp_path):
    model, _, _ = automatic
    (tmp_path / "case").mkdir()
    explicit = deepcopy(model.scenario)
    scenario = {k: v for k, v in explicit.items() if k != "mission_end"}
    request = {
        "scenario": scenario,
        "duration_mode": "automatic",
        "start_id": "a",
        "end_id": "b",
        "objective": "distance",
        "planning_mode": "conservative",
        "cell_m": 50,
    }
    with TestClient(create_app(tmp_path)) as client:
        endpoint = "/api/datasets/case/study/route"
        response = client.post(endpoint, json=request)
        assert response.status_code == 200 and response.json()["status"] == "success"
        exported = client.post(endpoint, json={**request, "export": True}).json()
        assert (
            exported["metadata"]["timing"]["estimated_arrival"]
            == response.json()["timing"]["estimated_arrival"]
        )
        assert client.post(endpoint, json={**request, "scenario": explicit}).status_code == 422
        old = client.post(
            endpoint, json={**request, "duration_mode": "explicit", "scenario": explicit}
        )
        assert (
            old.status_code == 200
            and old.json()["mission"]["mission_end"] == explicit["mission_end"]
        )


def test_automatic_preview_is_provisional_and_matches_verified_interval(automatic, tmp_path):
    model, counts, _ = automatic
    (tmp_path / "case").mkdir()
    departure = {k: v for k, v in model.scenario.items() if k != "mission_end"}
    with TestClient(create_app(tmp_path)) as client:
        response = client.post(
            "/api/datasets/case/study/layers/constraints",
            json={
                "duration_mode": "automatic",
                "scenario": departure,
                "start_id": "a",
                "end_id": "b",
                "planning_mode": "conservative",
            },
        )
        assert response.status_code == 200
        result = response.json()
        assert result["flight_interval"]["mode"] == "provisional"
        assert "not a successful route ETA" in result["flight_interval"]["interpretation"]
        assert (
            result["flight_interval"]["assessed_interval"]["mission_end"]
            == result["provenance"]["scenario"]["mission_end"]
        )
        assert counts == {"prepare": 1, "close": 1}
